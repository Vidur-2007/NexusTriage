import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockDay, mockOverview } from '@/mocks/features/l3-ops'
import { mockLive } from '@/mocks/features/l3-overload'
import { mockTrends } from '@/mocks/features/l3-trends'
import { useUi } from '@/store/ui'
import { Component as Ops } from './Ops'

const asked = vi.hoisted(() => ({ dates: [] as string[] }))

vi.mock('@/api/features/l3-ops', () => ({
  useOpsOverview: () => ({ data: mockOverview(), isPending: false, isError: false }),
  useOpsDay: (date: string) => {
    asked.dates.push(date)
    return { data: mockDay(date), isPending: false, isError: false }
  },
}))

vi.mock('@/api/features/l3-overload', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/features/l3-overload')>()),
  useOpsLive: () => ({ data: mockLive(), isError: false }),
}))

const trendsAsked = vi.hoisted(() => ({ simulate: [] as boolean[] }))
vi.mock('@/api/features/l3-trends', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/features/l3-trends')>()),
  useTrends: (simulate: boolean) => {
    trendsAsked.simulate.push(simulate)
    return { data: mockTrends(simulate), isError: false }
  },
}))

vi.mock('./ops/AskPanel', () => ({ AskPanel: () => null }))
vi.mock('./ops/Extras', () => ({ FlowPanel: () => null, TimesPanel: () => null, SummariesPanel: () => null, VisitSearchBox: () => null }))

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

describe('Ops dashboard', () => {
  beforeEach(() => vi.stubGlobal('ResizeObserver', NoopObserver))
  afterEach(() => {
    vi.unstubAllGlobals()
    useUi.getState().setLang('en')
  })

  it('shows the KPI row and labels every panel with its source', () => {
    render(<Ops />)
    expect(screen.getByRole('heading', { name: 'OPD operations' })).toBeInTheDocument()
    expect(screen.getByText('907')).toBeInTheDocument()
    expect(screen.getByText(/FCFS 38 → Nexus 0.3 min/)).toBeInTheDocument()
    const source = (name: string) => within(screen.getByRole('region', { name })).getByText(/pack|our pipeline|simulation/).dataset.source
    expect(source('Arrivals by hour')).toBe('pack')
    expect(source('Level mix')).toBe('pipeline')
    expect(source('Department load')).toBe('pipeline')
    expect(source('Arrival mode')).toBe('pack')
    expect(screen.getAllByText('simulation')[0]).toHaveAttribute('data-source', 'simulation')
    expect(within(screen.getByRole('region', { name: 'Complaint language' })).getByText('Hinglish')).toBeInTheDocument()
  })

  it('offers every ops table as CSV', () => {
    render(<Ops />)
    for (const name of ['days', 'hours-2026-08-25', 'levels-2026-08-25', 'departments-2026-08-25', 'weekday-hour', 'flags-2026-08-25', 'languages-2026-08-25', 'ages-2026-08-25', 'arrival-modes-2026-08-25', 'live-departments', 'trends']) {
      expect(screen.getByRole('button', { name: `Download ${name} as CSV` })).toBeEnabled()
    }
  })

  it('opens another day from the day strip and marks reduced sessions', async () => {
    render(<Ops />)
    const strip = screen.getByRole('listbox', { name: 'Days' })
    await userEvent.click(within(strip).getByRole('option', { name: /2026-08-15 Sat/ }))
    expect(asked.dates.at(-1)).toBe('2026-08-15')
    expect(screen.getByText('Holiday: Independence Day')).toBeInTheDocument()
    expect(within(strip).getAllByRole('option')).toHaveLength(38)
    expect(screen.getByRole('combobox')).toHaveValue('2026-08-15')
  })

  it('shows live department load from the queue with capacity marked simulated', () => {
    render(<Ops />)
    const panel = screen.getByRole('region', { name: 'Live department load' })
    expect(within(panel).getByText('live queue')).toHaveAttribute('data-source', 'queue')
    expect(within(panel).getByText('capacities:').querySelector('[data-simulated]')).not.toBeNull()
    const rows = within(panel).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(13)
    expect(rows[0]).toHaveAttribute('data-status', 'overloaded')
    expect(rows[0]).toHaveTextContent('General Medicine')
    expect(rows[0]).toHaveTextContent('91 / 85')
    expect(rows[1]).toHaveAttribute('data-status', 'busy')
    expect(rows.at(-1)).toHaveAttribute('data-status', 'ok')
    expect(within(panel).getByText('Queue time 10:42')).toBeInTheDocument()
  })

  it('shows the trends with the honest spike line, the outbreak toggle and the briefing link', async () => {
    render(<Ops />)
    const panel = screen.getByRole('region', { name: 'Fever, dengue and monsoon complaints' })
    expect(panel.querySelectorAll('figure[data-series]')).toHaveLength(7)
    expect(within(panel).queryAllByText('Simulated')).toHaveLength(0)
    await userEvent.click(within(panel).getByRole('checkbox', { name: 'Simulate outbreak' }))
    expect(trendsAsked.simulate.at(-1)).toBe(true)
    expect(within(panel).getByText(/Simulated outbreak: Dengue warning signs above the band/)).toBeInTheDocument()
    expect(within(panel).getAllByText('Simulated').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByRole('link', { name: /Print briefing/ })).toHaveAttribute('href', expect.stringContaining('/briefing?date=2026-08-25'))
  })

  it('is translated into Hindi', () => {
    useUi.getState().setLang('hi')
    render(<Ops />)
    expect(screen.getByRole('heading', { name: 'ओपीडी संचालन' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'हर घंटे आगमन' })).toBeInTheDocument()
    expect(screen.getAllByText('हमारी पाइपलाइन').length).toBeGreaterThan(0)
  })
})
