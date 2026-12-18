import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { AuditEntry } from '@/api/types'
import { filterAudit } from '@/mocks/features/l3-opsextra'
import { useUi } from '@/store/ui'
import { Component as Audit } from './Audit'

const entry = (id: number, action: string, actor_role: string, visit_id: string, ts: string): AuditEntry => ({
  id, ts, visit_id, actor_role, action, before_level: '', after_level: '', reason: '', config_hash: 'cfg12345', manifest_version: 'm', prev_hash: 'p', hash: `h${id}abcdefghij`,
})
const LOG = [
  entry(1, 'triage', 'nurse', 'OPD-A1', '2026-08-25T04:00:00+00:00'),
  entry(2, 'accept', 'nurse', 'OPD-A1', '2026-08-25T05:00:00+00:00'),
  entry(3, 'override', 'doctor', 'OPD-B2', '2026-08-26T05:00:00+00:00'),
]
const state = vi.hoisted(() => ({ paths: [] as string[], valid: true }))
vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  get: async (path: string) => {
    state.paths.push(path)
    return { ...filterAudit(LOG, new URLSearchParams(path.split('?')[1] ?? '')), chain_valid: state.valid }
  },
}))

const wrap = (url = '/audit') =>
  render(<MemoryRouter initialEntries={[url]}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Audit /></QueryClientProvider></MemoryRouter>)

describe('Audit page filters', () => {
  afterEach(() => {
    state.paths.length = 0
    state.valid = true
    useUi.getState().setLang('en')
  })

  it('filters by action, role and visit and keeps the chain badge for the whole log', async () => {
    wrap()
    expect(await screen.findByText('Chain valid ✓ · 3 entries')).toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText('Action'), 'accept')
    expect(await screen.findByText('1 of 3 match · showing 1')).toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(2)
    await userEvent.selectOptions(screen.getByLabelText('Action'), '')
    await userEvent.selectOptions(screen.getByLabelText('Role'), 'doctor')
    const rows = await screen.findAllByRole('row')
    expect(within(rows[1]!).getByText('OPD-B2')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Clear filters/ }))
    await userEvent.type(screen.getByLabelText('Visit'), 'a1')
    expect(await screen.findByText('2 of 3 match · showing 2')).toBeInTheDocument()
    expect(state.paths.at(-1)).toBe('/ops/audit?visit=a1')
  })

  it('sends the date with the reader time-zone offset and reads ?visit= from the link', async () => {
    wrap('/audit?visit=OPD-B2')
    expect(await screen.findByText('1 of 3 match · showing 1')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Date'), '2026-08-26')
    expect(state.paths.at(-1)).toMatch(/^\/ops\/audit\?visit=OPD-B2&date=2026-08-26&tz_offset_min=-?\d+$/)
  })

  it('still shows a broken chain while filtered, in Hindi', async () => {
    state.valid = false
    useUi.getState().setLang('hi')
    wrap('/audit?visit=OPD-A1')
    expect(await screen.findByRole('alert')).toHaveTextContent('श्रृंखला टूटी')
    expect(screen.getByRole('columnheader', { name: 'कार्रवाई' })).toBeInTheDocument()
  })
})
