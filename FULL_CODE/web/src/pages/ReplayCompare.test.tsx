import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReplayRow } from '@/api/features/l3-replay'
import { mockOverview } from '@/mocks/features/l3-ops'
import { Component as ReplayCompare } from './ReplayCompare'

const row = (visit_id: string, level: string, arrival_min: number, start_min: number, end_min: number): ReplayRow => ({ visit_id, level, arrival_min, start_min, end_min })
// FCFS sees in arrival order; Nexus sees the Level 2 patient first and the Level 5 patient later.
const FCFS = [row('A', '5', 0, 0, 30), row('B', '2', 5, 30, 40), row('C', '4', 6, 40, 50)]
const NEXUS = [row('A', '5', 0, 0, 30), row('B', '2', 5, 30, 40), row('C', '4', 6, 40, 50), row('D', '5', 7, 50, 60)]
const asked = vi.hoisted(() => ({ doctors: [] as number[] }))

vi.mock('@/api/features/l3-ops', () => ({ useOpsOverview: () => ({ data: mockOverview() }) }))
vi.mock('@/api/features/l3-replay', () => ({
  useReplayDay: (date: string, doctors: number) => {
    asked.doctors.push(doctors)
    return { data: { date, fcfs: FCFS, nexus: NEXUS }, isError: false, isFetching: false }
  },
}))

describe('side-by-side replay', () => {
  beforeEach(() => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  })
  afterEach(() => vi.restoreAllMocks())

  it('shows both policies from one timeline with the sources caption', () => {
    render(<ReplayCompare />)
    expect(screen.getByRole('region', { name: 'First come, first served' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Nexus priority' })).toBeInTheDocument()
    expect(screen.getByText(/Arrivals and consult times: pack arrival_log\. Levels: our pipeline\. Order and start times: simulation, 2 doctors\./)).toBeInTheDocument()
    expect(screen.getByRole('combobox')).toHaveValue('2026-08-10')
  })

  it('moves the counters with the scrubber', () => {
    render(<ReplayCompare />)
    fireEvent.change(screen.getByRole('slider', { name: 'Time of day' }), { target: { value: '20' } })
    expect(screen.getByText('08:20')).toBeInTheDocument()
    const fcfs = screen.getByRole('region', { name: 'First come, first served' })
    expect(within(fcfs).getByText('seen 1 / arrived 3')).toBeInTheDocument()
    expect(within(fcfs).getByText('Emergencies waiting now').nextSibling).toHaveTextContent('1')
    expect(within(fcfs).getByText('Longest emergency wait now').nextSibling).toHaveTextContent('15 min')
  })

  it('keeps the cost to Level 5 visible', () => {
    render(<ReplayCompare />)
    fireEvent.change(screen.getByRole('slider', { name: 'Time of day' }), { target: { value: '55' } })
    const nexus = screen.getByRole('region', { name: 'Nexus priority' })
    const l5 = within(nexus).getByText('Level 5 median wait so far').parentElement!
    expect(l5).toHaveTextContent('22 min') // median of 0 and 43
    expect(l5).toHaveAttribute('data-cost')
  })

  it('marks other doctor counts as a simulated what-if', async () => {
    render(<ReplayCompare />)
    expect(screen.getAllByText('Simulated')).toHaveLength(1)
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Doctors' })).getByRole('radio', { name: '3' }))
    expect(asked.doctors.at(-1)).toBe(3)
    expect(screen.getAllByText('Simulated')).toHaveLength(2)
    expect(screen.getByText(/simulation, 3 doctors\./)).toBeInTheDocument()
  })
})
