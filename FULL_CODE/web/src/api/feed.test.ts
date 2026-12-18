import { matchesType } from './feed'
import { applyQueueEvent, isQueueEvent } from './ws'
import type { QueueItem } from './types'

const item = (visit_id: string, level: QueueItem['level'] = 4): QueueItem => ({
  visit_id, level, triaged_level: level, department: 'General Medicine', red_flags: [], arrival_ts: '2026-08-25T09:00:00',
  waited_min: 3, status: 'waiting', overdue: false, lane: 'main',
})

describe('feature feed', () => {
  it('matches exact types and whole features', () => {
    expect(matchesType('alerts.raised')).toBe(true)
    expect(matchesType('alerts.raised', ['alerts.raised'])).toBe(true)
    expect(matchesType('alerts.acked', ['alerts.*'])).toBe(true)
    expect(matchesType('alertsx.acked', ['alerts.*'])).toBe(false)
    expect(matchesType('tokens.called', ['alerts.*', 'upsert'])).toBe(false)
  })

  it('feature events never reach the queue cache', () => {
    expect(isQueueEvent({ type: 'upsert', item: item('OPD-A') })).toBe(true)
    expect(isQueueEvent({ type: 'remove', item: item('OPD-A') })).toBe(true)
    expect(isQueueEvent({ type: 'alerts.raised', item: item('OPD-A') })).toBe(false)
    expect(isQueueEvent({ type: 'tokens.called', visit_id: 'OPD-A' } as { type: string })).toBe(false)
    expect(isQueueEvent({ type: 'upsert' })).toBe(false)
    const queue = applyQueueEvent([item('OPD-A')], { type: 'upsert', item: item('OPD-B', 2) })
    expect(queue.map((i) => i.visit_id)).toEqual(['OPD-B', 'OPD-A'])
  })
})
