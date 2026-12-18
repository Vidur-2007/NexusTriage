import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Scenario } from '@/api/features/l3-twin'
import { mockOptimise, mockTwin, mockTwinConfig } from '@/mocks/features/l3-twin'
import { useUi } from '@/store/ui'
import { Component as Twin } from './Twin'

const calls = vi.hoisted(() => ({ runs: [] as unknown[], saves: [] as unknown[] }))
vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  get: async (path: string) => (path === '/twin/config' ? mockTwinConfig() : path === '/twin/scenarios' ? [] : { days: [], heatmap: [] }),
  post: async (path: string, body: unknown) => {
    if (path === '/twin/run') {
      calls.runs.push(body)
      return mockTwin(body as Scenario)
    }
    if (path === '/twin/optimise') return mockOptimise((body as { all_p90_max: number }).all_p90_max)
    calls.saves.push(body)
    return { id: 1 }
  },
}))

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Twin />
    </QueryClientProvider>,
  )

describe('Scenario lab', () => {
  beforeEach(() => {
    calls.runs.length = 0
    calls.saves.length = 0
    vi.stubGlobal('ResizeObserver', NoopObserver)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    useUi.getState().setLang('en')
  })

  it("runs the brief's day first and labels everything simulated", async () => {
    renderPage()
    expect(await screen.findByText(/No triage desk/)).toBeInTheDocument()
    expect(calls.runs[0]).toMatchObject({ doctors: 2, policy: 'nexus', surge: null, nurses: 0 })
    expect(document.querySelectorAll('[data-simulated]').length).toBeGreaterThanOrEqual(3)
    expect(screen.getAllByText(/Doctor \d/)).toHaveLength(2)
  })

  it('runs a mass-casualty scenario only when Run is pressed', async () => {
    renderPage()
    await screen.findByText(/No triage desk/)
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Policy' })).getByRole('radio', { name: 'FCFS' }))
    await userEvent.click(screen.getAllByRole('checkbox', { name: 'On' })[1]!)
    expect(screen.getByText('Changed: press Run to see the result.')).toBeInTheDocument()
    expect(calls.runs).toHaveLength(1)
    await userEvent.click(screen.getByRole('button', { name: 'Run' }))
    expect(await screen.findByText(/The 20 surge patients from 10:00 waited 36 min/)).toBeInTheDocument()
    expect(calls.runs.at(-1)).toMatchObject({ policy: 'fcfs', surge: { at: '10:00', n: 20 } })
  })

  it('saves a scenario and shows the optimiser result in words', async () => {
    renderPage()
    await screen.findByText(/No triage desk/)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(calls.saves).toHaveLength(1)
    await userEvent.click(screen.getByRole('button', { name: 'Optimise' }))
    expect(await screen.findByText(/Best: 1 all day, 3 from 09:00 to 12:00, 13.0 doctor-hours/)).toBeInTheDocument()
    expect(screen.getByText(/The brief's 2 doctors: 13.0 doctor-hours/)).toBeInTheDocument()
  })

  it('reads in Telugu', async () => {
    useUi.getState().setLang('te')
    renderPage()
    expect(await screen.findByRole('heading', { name: /సన్నివేశ ప్రయోగశాల/ })).toBeInTheDocument()
  })
})
