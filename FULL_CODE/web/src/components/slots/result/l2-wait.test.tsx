import { render, screen } from '@testing-library/react'
import type { DelayReason, WaitEstimate } from '@/api/features/l2-waits'
import type { TriageResult } from '@/api/types'
import L2ResultWait from './l2-wait'

const state: { est?: WaitEstimate; reasons: DelayReason[] } = { reasons: [] }
vi.mock('@/api/features/l2-waits', async (orig) => ({
  ...(await orig<typeof import('@/api/features/l2-waits')>()),
  useWaitFor: () => state.est,
  useDelayReasons: () => ({ data: state.reasons }),
}))

const result = { visit_id: 'OPD-1' } as TriageResult

describe('result-card l2-wait (F34 reasons)', () => {
  it('adds why the wait is long', () => {
    state.est = { visit_id: 'OPD-1', position: 9, ahead: { '5': 8 }, minutes_p10: 20, minutes_p50: 34, minutes_p90: 61, assumes: '' }
    state.reasons = [
      { code: 'emergencies_ahead', n: 2, usual: null, weekday: null, hour: null, room: '', simulated: false },
      { code: 'room_on_break', n: null, usual: null, weekday: null, hour: null, room: 'Room 2', simulated: true },
    ]
    render(<L2ResultWait result={result} />)
    expect(screen.getByTestId('l2-wait-reasons')).toHaveTextContent('Why: 2 emergencies arrived ahead of you · Room 2 on break (simulated)')
  })

  it('shows no reasons line without reasons', () => {
    state.reasons = []
    render(<L2ResultWait result={result} />)
    expect(screen.queryByTestId('l2-wait-reasons')).toBeNull()
  })
})
