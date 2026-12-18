import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { simulateDay } from '@/mocks/fixtures/generate'
import { SimPanel } from './SimPanel'

const calls = vi.hoisted(() => ({ doctors: [] as number[] }))

vi.mock('@/api/features/l3-staffing', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/features/l3-staffing')>()
  const row = (doctors: number, policy: 'fcfs' | 'nexus') => ({
    doctors, policy, emergency_median: 1, emergency_p90: 2, all_p90: 80 / doctors, level5_median: null, utilisation: Math.min(0.999, 0.98 * (2 / doctors)), simulated: doctors !== 2,
  })
  return {
    ...real,
    useSimulationAt: (date: string, doctors: number) => {
      calls.doctors.push(doctors)
      return { data: simulateDay(date), isPending: false, isError: false, error: null }
    },
    useStaffing: (date: string) => ({ data: { date, brief_doctors: 2, rows: [1, 2, 3, 4, 5].map((d) => row(d, 'nexus')), reference: row(2, 'fcfs'), source: '' }, isError: false }),
  }
})

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() { return [] }
}

describe('SimPanel staffing what-if', () => {
  beforeEach(() => {
    vi.stubGlobal('IntersectionObserver', NoopObserver)
    vi.stubGlobal('ResizeObserver', NoopObserver)
  })
  afterEach(() => vi.unstubAllGlobals())

  it('starts at the brief\'s 2 doctors and re-simulates at another count, marked simulated', async () => {
    render(<SimPanel date="2026-08-25" />)
    const picker = screen.getByRole('radiogroup', { name: 'Doctors' })
    expect(screen.getByRole('radio', { name: '2' })).toHaveAttribute('aria-checked', 'true')
    expect(picker.querySelectorAll('[role="radio"]')).toHaveLength(5)
    expect(screen.getByText(/2 doctors is the brief; other counts are what-if/).querySelector('[data-simulated]')).toBeNull()
    expect(screen.getByText(/patients, 2 doctors\)/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('radio', { name: '3' }))
    expect(calls.doctors.at(-1)).toBe(3)
    expect(screen.getByText(/2 doctors is the brief/).querySelector('[data-simulated]')).not.toBeNull()
    expect(screen.getByText(/patients, 3 doctors, simulated\)/)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Wait p90 by doctors: 1 doctors/ })).toBeInTheDocument()
    expect(screen.getByText(/Doctors busy: 1 → 100% · 2 → 98% · 3 → 65%/)).toBeInTheDocument()
  })
})
