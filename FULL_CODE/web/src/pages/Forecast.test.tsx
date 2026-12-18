import { render, screen } from '@testing-library/react'
import { mockCapacity, mockEvaluation, mockForecast, mockStaffing } from '@/mocks/features/l3-forecast'
import { useUi } from '@/store/ui'
import { Component as Forecast } from './Forecast'

const state = vi.hoisted(() => ({ late: true }))
vi.mock('@/api/features/l3-forecast', async (importOriginal) => {
  const { mockCapacity: cap, mockEvaluation: ev, mockForecast: fc, mockStaffing: st } = await import('@/mocks/features/l3-forecast')
  return {
    ...(await importOriginal<typeof import('@/api/features/l3-forecast')>()),
    useForecast: () => ({ data: fc(), isError: false }),
    useForecastEvaluation: () => ({ data: ev(), isError: false }),
    useCapacity: () => ({ data: cap(state.late), isError: false }),
    useStaffingRecommendation: () => ({ data: st(), isError: false }),
  }
})

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

describe('Forecast', () => {
  beforeEach(() => vi.stubGlobal('ResizeObserver', NoopObserver))
  afterEach(() => {
    vi.unstubAllGlobals()
    useUi.getState().setLang('en')
    state.late = true
  })

  it('shows the day forecast, the accuracy vs last week and the sources', () => {
    render(<Forecast />)
    expect(mockForecast().total).toBeGreaterThan(0)
    expect(screen.getByText(/About 1148 arrivals expected \(Mon profile\), 63 of them emergencies/)).toBeInTheDocument()
    expect(screen.getByText(/The pack has 1142 that day/)).toBeInTheDocument()
    expect(screen.getByText(/weekday profile 6.9%, same weekday last week 8.4%/)).toBeInTheDocument()
    expect(screen.getByText(/The profile beats the naive guess\./)).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Error by day' })).toHaveTextContent('26.1%')
    expect(mockEvaluation().days).toHaveLength(3)
  })

  it('says when the queue clears and labels beds and staffing as simulated', () => {
    render(<Forecast />)
    expect(screen.getByText('At this rate the queue clears at 14:39, 39 min after closing.')).toBeInTheDocument()
    expect(screen.getByText('Casualty beds: 2 of 6 in use')).toBeInTheDocument()
    expect(document.querySelectorAll('[data-simulated]').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('2 all day, 4 from 10:00 to 12:00')).toBeInTheDocument()
    expect(mockStaffing()).toHaveLength(2)
    expect(mockCapacity(false).minutes_after_close).toBe(0)
  })

  it('reads the on-time case in Hindi', () => {
    state.late = false
    useUi.getState().setLang('hi')
    render(<Forecast />)
    expect(screen.getByText(/कतार बंद होने \(14:00\) तक खाली/)).toBeInTheDocument()
  })
})
