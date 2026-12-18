import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { DueRecheck, WaitEstimate } from '@/api/features/l2-waits'
import type { QueueItem } from '@/api/types'
import L2Reassess from './l2-reassess'
import L2Wait from './l2-wait'

const state: { est?: WaitEstimate; due?: DueRecheck } = {}
vi.mock('@/api/features/l2-waits', async (orig) => ({
  ...(await orig<typeof import('@/api/features/l2-waits')>()),
  useWaitFor: () => state.est,
  useDueFor: () => state.due,
}))

const item: QueueItem = {
  visit_id: 'OPD-TEST0001', level: 3, triaged_level: 3, department: 'General Medicine', red_flags: [],
  arrival_ts: '2026-08-25T09:00:00', waited_min: 64, status: 'waiting', overdue: true, lane: 'main',
}

describe('queue-row l2-wait', () => {
  afterEach(() => {
    state.est = undefined
    state.due = undefined
  })

  it('shows ~p50 with the band and position in the tooltip', () => {
    state.est = { visit_id: item.visit_id, position: 14, ahead: { '3': 13 }, minutes_p10: 8.2, minutes_p50: 12.4, minutes_p90: 17.4, assumes: '' }
    render(<L2Wait item={item} />)
    const badge = screen.getByTestId('l2-wait')
    expect(badge).toHaveTextContent('~12 min')
    expect(badge).toHaveAttribute('title', expect.stringContaining('8–17 min (p10–p90) · position 14'))
    expect(badge).toHaveAttribute('title', expect.stringContaining('Assumes no new emergencies'))
  })

  it('shows under a minute and hours sensibly', () => {
    state.est = { visit_id: item.visit_id, position: 1, ahead: {}, minutes_p10: 0, minutes_p50: 0, minutes_p90: 0.4, assumes: '' }
    const { rerender } = render(<L2Wait item={item} />)
    expect(screen.getByTestId('l2-wait')).toHaveTextContent('~<1 min')
    state.est = { ...state.est, minutes_p50: 95 }
    rerender(<L2Wait item={item} />)
    expect(screen.getByTestId('l2-wait')).toHaveTextContent('~1 h 35')
  })

  it('renders nothing for a patient with no estimate (called or seen)', () => {
    const { container } = render(<L2Wait item={item} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('queue-row l2-reassess', () => {
  it('links to the console in re-check mode and says why', () => {
    state.due = { visit_id: item.visit_id, level: '3', waited_min: 64, due_since_min: 4, kind: 'first', interval_min: 60, reason: '', unattended: false }
    render(<MemoryRouter><L2Reassess item={item} /></MemoryRouter>)
    const link = screen.getByRole('link', { name: 'Re-check vitals' })
    expect(link).toHaveAttribute('href', '/console?load=OPD-TEST0001&recheck=1')
    expect(link).toHaveAttribute('title', 'Waited 64 min, Level 3 target is 60 min (primer Section 2)')
    expect(screen.queryByText('Unattended')).toBeNull()
  })

  it('flags an unattended patient in red', () => {
    state.due = { visit_id: item.visit_id, level: '3', waited_min: 130, due_since_min: 70, kind: 'first', interval_min: 60, reason: '', unattended: true }
    render(<MemoryRouter><L2Reassess item={item} /></MemoryRouter>)
    expect(screen.getByText('Unattended')).toBeInTheDocument()
  })

  it('renders nothing when no re-check is due', () => {
    state.due = undefined
    const { container } = render(<MemoryRouter><L2Reassess item={item} /></MemoryRouter>)
    expect(container).toBeEmptyDOMElement()
  })
})
