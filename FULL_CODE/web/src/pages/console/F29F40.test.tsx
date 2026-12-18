import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import type { Prealert } from '@/api/features/l1-prealert'
import PrealertBanners from '@/components/slots/overlay/l1-prealert'
import { AUTOSAVE_KEY } from '@/lib/offline/autosave'
import agreement from '@/lib/offline/agreement.json'
import { addToOutbox, flushOutbox, outboxItems } from '@/lib/offline/outbox'
import { cachePut, resetMemoryStore } from '@/lib/offline/store'
import { Component as Console } from '@/pages/Console'
import { useUi } from '@/store/ui'
import { IntakeForm } from './IntakeForm'
import { prealertValues } from './prealertParam'

const server = vi.hoisted(() => {
  class ApiError extends Error {
    status: number
    detail: unknown
    constructor(status: number, detail: unknown) {
      super(String(detail))
      this.status = status
      this.detail = detail
    }
  }
  return { get: vi.fn(), post: vi.fn(), ApiError }
})
vi.mock('@/api/client', () => ({ get: server.get, post: server.post, USE_MOCKS: false, ApiError: server.ApiError, apiUrl: (p: string) => p, wsUrl: (p: string) => p }))
vi.mock('@/api/feed', () => ({ useFeed: () => undefined, subscribeFeed: () => () => undefined }))
vi.mock('@/api/features/l1-risk', async (orig) => ({ ...(await orig<object>()), useVitalBands: () => ({ data: undefined }) }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), message: vi.fn(), warning: vi.fn() } }))

const el = (id: string) => document.getElementById(id)!
const NO_SERVER = () => Promise.reject(new TypeError('Failed to fetch'))

function wrap(ui: ReactNode, path = '/console') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

const req = (id: string, spo2 = 97) => ({ visit_id: id, age_years: 40, age_months: null, sex: 'M' as const, pregnant: null, arrival_mode: 'walk-in' as const, bp_systolic: null, bp_diastolic: null, pulse_bpm: null, temp_c: null, spo2_pct: spo2, chief_complaint: 'khansi', known_conditions: null, current_medications: null })

beforeAll(() => {
  vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} unobserve() {} })
})

beforeEach(() => {
  resetMemoryStore()
  localStorage.clear()
  server.get.mockReset()
  server.post.mockReset()
  useUi.setState({ lang: 'en', role: 'nurse' })
})

describe('F29 outbox', () => {
  it('sends in entry order, drops a refused form, and stops (keeping the rest) when the server is gone again', async () => {
    for (const id of ['OPD-A', 'OPD-B', 'OPD-C', 'OPD-D']) await addToOutbox(req(id), 2)
    expect((await outboxItems())[0]!.request.arrival_ts).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$/)
    const sent: string[] = []
    const send = vi.fn((r: { visit_id?: string | null }) => {
      sent.push(r.visit_id!)
      if (r.visit_id === 'OPD-B') return Promise.reject(new server.ApiError(422, 'bad age'))
      if (r.visit_id === 'OPD-C') return Promise.reject(new TypeError('Failed to fetch'))
      return Promise.resolve({ visit_id: r.visit_id, level: '2' } as never)
    })
    const report = await flushOutbox(send as never)
    expect(sent).toEqual(['OPD-A', 'OPD-B', 'OPD-C'])
    expect(report.sent.map((s) => s.item.request.visit_id)).toEqual(['OPD-A'])
    expect(report.rejected.map((s) => s.detail)).toEqual(['bad age'])
    expect(report.left).toBe(2)
    expect((await outboxItems()).map((i) => i.request.visit_id)).toEqual(['OPD-C', 'OPD-D'])
  })
})

describe('F29 autosave', () => {
  it('saves every change and offers to restore it on the next load', async () => {
    const user = userEvent.setup()
    const first = wrap(<IntakeForm onSubmit={() => undefined} pending={false} />)
    await user.type(el('age_years'), '67')
    await user.type(el('spo2_pct'), '90')
    await waitFor(() => expect(JSON.parse(localStorage.getItem(AUTOSAVE_KEY) ?? '{}').values?.spo2_pct).toBe('90'))
    first.unmount()

    wrap(<IntakeForm onSubmit={() => undefined} pending={false} />)
    expect(screen.getByText(/Restore unsaved form\?/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Restore' }))
    expect(el('age_years')).toHaveValue('67')
    expect(el('spo2_pct')).toHaveValue('90')
    expect(screen.queryByText(/Restore unsaved form\?/)).not.toBeInTheDocument()
  })

  it('discarding forgets the saved form', async () => {
    localStorage.setItem(AUTOSAVE_KEY, JSON.stringify({ saved_at: new Date().toISOString(), values: { age_years: '5' } }))
    const user = userEvent.setup()
    wrap(<IntakeForm onSubmit={() => undefined} pending={false} />)
    await user.click(screen.getByRole('button', { name: 'Discard' }))
    expect(localStorage.getItem(AUTOSAVE_KEY)).toBeNull()
    expect(el('age_years')).toHaveValue('')
  })
})

describe('F29 console with no server', () => {
  it('runs the cached vital rules, says "Level at least 2" and keeps the form in the outbox', async () => {
    await cachePut('/reference/offline-rules', { saved_at: '2026-08-25T09:00:00Z', data: agreement.offline_rules })
    server.get.mockImplementation((path: string) => (path.startsWith('/demo') ? Promise.resolve([]) : NO_SERVER()))
    server.post.mockImplementation(NO_SERVER)
    const user = userEvent.setup()
    wrap(<Console />)
    await user.type(el('age_years'), '40')
    await user.click(screen.getByText('Male', { exact: true }))
    await user.click(screen.getByText('Walk-in', { exact: true }))
    await user.type(el('spo2_pct'), '88')
    await user.type(el('chief_complaint'), 'saans phool rahi hai')
    await user.click(screen.getByRole('button', { name: /Triage/ }))

    expect(await screen.findByText('Server offline: rule check only')).toBeInTheDocument()
    expect(document.querySelector('[data-offline-result]')).toHaveTextContent('Level at least 2. Full triage when back online.')
    expect(screen.getByText('SpO2 88 < 92 → at least Level 2')).toBeInTheDocument()
    expect(await screen.findByText('1 form(s) in the outbox')).toBeInTheDocument()
    const [item] = await outboxItems()
    expect(item!.request.spo2_pct).toBe(88)
    expect(item!.floor).toBe(2)
    expect(localStorage.getItem(AUTOSAVE_KEY)).toBeNull()
  })
})

const PA: Prealert = {
  id: 7, status: 'en_route', created_at: '2026-08-25T09:00:00', eta_at: '2026-08-25T09:08:00', arrived_at: null,
  eta_min: 8, age_years: 45, sex: 'M', what: 'road accident', spo2_pct: 93, pulse_bpm: 118, simulated: true,
}

function Where() {
  const loc = useLocation()
  return <p>at {loc.pathname + loc.search}</p>
}

describe('F40 ambulance pre-alert', () => {
  it('maps a pre-alert into the console form as ambulance-referred', () => {
    const v = prealertValues(PA)
    expect(v).toMatchObject({ age_years: '45', sex: 'M', arrival_mode: 'ambulance-referred', chief_complaint: 'road accident', spo2_pct: '93', pulse_bpm: '118', bp_systolic: '' })
  })

  it('counts down in a banner, labelled simulated, and "Start triage" marks it arrived then opens the console', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    vi.setSystemTime(new Date('2026-08-25T09:00:00'))
    server.get.mockResolvedValue({ now: '2026-08-25T09:00:00', prealerts: [PA] })
    server.post.mockResolvedValue({ ...PA, status: 'arrived' })
    wrap(
      <Routes>
        <Route path="/queue" element={<PrealertBanners />} />
        <Route path="/console" element={<Where />} />
      </Routes>,
      '/queue',
    )
    expect(await screen.findByText('Ambulance in 8 min: 45 M, road accident')).toBeInTheDocument()
    expect(document.querySelector('[data-simulated]')).not.toBeNull()
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    await user.click(screen.getByRole('button', { name: 'Start triage' }))
    expect(server.post).toHaveBeenCalledWith('/prealerts/7/arrived', { role: 'nurse' })
    expect(await screen.findByText('at /console?prealert=7')).toBeInTheDocument()
    vi.useRealTimers()
  })
})
