import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { mockFlow, mockSearch, mockSummaries, mockTimes } from '@/mocks/features/l3-opsextra'
import { useUi } from '@/store/ui'
import { toCsv } from './csv'
import { FlowPanel, SummariesPanel, TimesPanel, VisitSearchBox } from './Extras'

const state = vi.hoisted(() => ({ filled: true, paths: [] as string[] }))
vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  get: async (path: string) => {
    state.paths.push(path)
    if (path.startsWith('/ops/flow')) return mockFlow()
    if (path.startsWith('/ops/summaries')) return mockSummaries()
    if (path.startsWith('/ops/times')) return mockTimes(state.filled)
    return mockSearch(decodeURIComponent(path.split('q=')[1] ?? ''))
  },
}))

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

const wrap = (ui: React.ReactNode) =>
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider></MemoryRouter>)

describe('Ops extras', () => {
  beforeEach(() => vi.stubGlobal('ResizeObserver', NoopObserver))
  afterEach(() => {
    vi.unstubAllGlobals()
    state.filled = true
    state.paths.length = 0
    useUi.getState().setLang('en')
  })

  it('quotes CSV cells and keeps formulas as text', () => {
    expect(toCsv([{ a: 'x,y', b: 'say "hi"', c: '=1+1', d: -3, e: null }])).toBe('a,b,c,d,e\r\n"x,y","say ""hi""",\'=1+1,-3,\r\n')
  })

  it('shows measured times and rooms, or says how to fill them', async () => {
    const { unmount } = wrap(<TimesPanel />)
    const panel = await screen.findByRole('region', { name: 'Measured call and consult times (today)' })
    expect(await within(panel).findByText('7.5 min')).toBeInTheDocument()
    expect(within(panel).getByText('No room')).toBeInTheDocument()
    expect(within(panel).getByRole('button', { name: /Download rooms-2026-08-25 as CSV/ })).toBeEnabled()
    unmount()
    state.filled = false
    wrap(<TimesPanel />)
    expect(await screen.findByText(/No calls recorded yet\. Call and mark patients seen/)).toBeInTheDocument()
  })

  it('switches summaries between weeks and months and marks partial months', async () => {
    wrap(<SummariesPanel />)
    expect(await screen.findByText('Week of 2026-08-03')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'Months' }))
    expect(screen.getByText('2026-08')).toBeInTheDocument()
    expect(screen.getByText('partial')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Download summary-months as CSV' })).toBeEnabled()
  })

  it('draws the flow with a CSV of its links', async () => {
    wrap(<FlowPanel date="2026-08-25" />)
    expect(await screen.findByRole('img', { name: 'Patient flow for 100 visits' })).toBeInTheDocument()
    expect(state.paths).toContain('/ops/flow?date=2026-08-25')
    expect(screen.getByRole('button', { name: 'Download flow-2026-08-25 as CSV' })).toBeEnabled()
  })

  it('searches visits by token and complaint and links to the journey page, in Hindi too', async () => {
    useUi.getState().setLang('hi')
    wrap(<VisitSearchBox />)
    await userEvent.type(screen.getByRole('searchbox'), 'chest pain')
    const results = await screen.findByRole('region', { name: 'खोज परिणाम' })
    const link = await within(results).findByRole('link', { name: /OPD-MOCK0001/ })
    expect(link).toHaveAttribute('href', '/emergencies?visit=OPD-MOCK0001')
    expect(within(link).getByText('शिकायत')).toBeInTheDocument()
    await userEvent.clear(screen.getByRole('searchbox'))
    await userEvent.type(screen.getByRole('searchbox'), '#4')
    expect(await within(await screen.findByRole('region', { name: 'खोज परिणाम' })).findByRole('link', { name: /OPD-MOCK0002/ })).toBeInTheDocument()
  })
})
