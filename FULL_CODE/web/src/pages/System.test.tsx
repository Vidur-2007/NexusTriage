import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockSystem } from '@/mocks/features/l3-system'
import { useUi } from '@/store/ui'
import { Component as System } from './System'

const state = vi.hoisted(() => ({ fail: false, posts: [] as { path: string; body: unknown }[] }))
vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  get: async () => {
    if (state.fail) throw new Error('down')
    return mockSystem()
  },
  post: async (path: string, body: unknown) => {
    state.posts.push({ path, body })
    return { path: 'backups/nexus-x.db', file: 'nexus-x.db', size_bytes: 4_200_000, at: '2026-08-25T09:00:00', seconds: 0.05 }
  },
}))

const wrap = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><System /></QueryClientProvider>)

describe('System page', () => {
  afterEach(() => {
    state.posts.length = 0
    state.fail = false
    useUi.getState().setLang('en')
  })

  it('shows status tiles, downtime and events', async () => {
    wrap()
    expect(await screen.findByText('Stub priors')).toBeInTheDocument()
    expect(screen.getByText('4.1 / 18.6 ms')).toBeInTheDocument()
    expect(screen.getByText(/WAL · WAL 120 kB/)).toBeInTheDocument()
    expect(screen.getByText('None yet')).toBeInTheDocument()
    expect(screen.getByText('590 min')).toBeInTheDocument()
    expect(screen.getByText('clean stop')).toBeInTheDocument()
    expect(screen.getByText('integrity')).toBeInTheDocument()
  })

  it('backs up on demand as admin and reports the file', async () => {
    wrap()
    await userEvent.click(await screen.findByRole('button', { name: /Back up now/ }))
    expect(await screen.findByText(/Backed up: nexus-x\.db \(4\.2 MB, 0\.05 s\)/)).toBeInTheDocument()
    expect(state.posts).toEqual([{ path: '/system/backup', body: { role: 'admin' } }])
  })

  it('renders in Hindi', async () => {
    useUi.getState().setLang('hi')
    wrap()
    expect(await screen.findByText('सिस्टम')).toBeInTheDocument()
    expect(await screen.findByText('अभी बैकअप लें', { exact: false })).toBeInTheDocument()
  })

  it('says so when status is unavailable', async () => {
    state.fail = true
    wrap()
    expect(await screen.findByText(/System status is not available/)).toBeInTheDocument()
  })
})
