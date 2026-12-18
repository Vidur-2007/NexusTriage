import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { BoardCase, CaseTimeline, EmergencyBoard, TimelineEvent } from '@/api/features/l1-emergency'
import { useUi } from '@/store/ui'
import { Component as Emergencies } from '../Emergencies'
import { stepDelay } from './replay'

const server = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('@/api/client', () => ({ get: server.get, post: vi.fn(), USE_MOCKS: false, ApiError: class extends Error {} }))
vi.mock('@/api/feed', () => ({ useFeed: () => undefined }))

const CASE: BoardCase = {
  visit_id: 'OPD-LECPT6RK', level: '2', triaged_level: '2', department: 'Emergency/Casualty', red_flags: ['RF_CHEST_PAIN_CARDIAC'],
  arrival_ts: '2026-08-25T10:23:01', status: 'waiting', waited_min: 4, called_at: null, seen_at: null, alert_status: 'acked', alert_simulated: true,
}
const SEEN: BoardCase = { ...CASE, visit_id: 'OPD-SEEN0001', status: 'seen', waited_min: 12, alert_status: 'closed', alert_simulated: false }
const BOARD: EmergencyBoard = { date: '2026-08-25', now: '2026-08-25T10:27:00', levels: ['1', '2', 'ABSTAIN'], cases: [CASE, SEEN] }
const ev = (kind: TimelineEvent['kind'], ts: string, min: number, label: string, simulated = false): TimelineEvent => ({ ts, kind, label, minutes_from_arrival: min, simulated, actor: '' })
const TIMELINE: CaseTimeline = {
  visit_id: CASE.visit_id, arrival_ts: CASE.arrival_ts, level: '2', triaged_level: '2', department: 'Emergency/Casualty', status: 'waiting',
  events: [
    ev('arrived', '2026-08-25T10:23:01', 0, 'Arrived'),
    ev('triaged', '2026-08-25T10:23:01', 0, 'Triaged: Level 2'),
    ev('alert_acked', '2026-08-25T10:24:30', 1.5, 'Alert acknowledged by simulated responder after 89 s', true),
  ],
  comparison: {
    visit_id: CASE.visit_id, opd_date: '2026-08-25', arrival_ts: '2026-08-25T10:23:01', fcfs_start: '2026-08-25T11:00:09', fcfs_wait_min: 37.1,
    nexus_start_simulated: '2026-08-25T10:23:09', nexus_wait_min_simulated: 0.1, minutes_saved: 37, nexus_level_simulated: '2', doctors: 2,
    simulated: ['nexus_start_simulated', 'nexus_wait_min_simulated', 'minutes_saved'], source: 'FCFS start: arrival_log…',
  },
  comparison_note: 'FCFS start: arrival_log…',
}

function renderPage(url = '/emergencies') {
  server.get.mockImplementation((path: string) => Promise.resolve(path.startsWith('/emergency/cases') ? BOARD : TIMELINE))
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}>
        <Emergencies />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('emergency board', () => {
  beforeEach(() => useUi.setState({ lang: 'en', motion: 'full' }))
  afterEach(() => vi.resetAllMocks())

  it('lists the day and filters to cases not yet seen', async () => {
    renderPage()
    const board = await screen.findByRole('list', { name: 'Emergencies of the day' })
    expect(await within(board).findAllByRole('button')).toHaveLength(2)
    expect(within(board).getByText('seen after 12 min')).toBeInTheDocument()
    await userEvent.click(screen.getByLabelText('Not yet seen'))
    expect(within(board).getAllByRole('button')).toHaveLength(1)
    expect(screen.getByText('Pick a case on the left to see its journey.')).toBeInTheDocument()
  })

  it('opens ?visit= with minutes saved, labelled simulated, and the journey', async () => {
    renderPage('/emergencies?visit=OPD-LECPT6RK')
    const card = await screen.findByTestId('saved-card')
    expect(card).toHaveTextContent('Seen 37 min earlier than first-come-first-served')
    expect(card).toHaveTextContent('FCFS time from the pack; Nexus time simulated, 2 doctors')
    expect(card).toHaveTextContent('11:00:09')
    expect(card).toHaveTextContent('10:23:09')
    expect(card.querySelector('[data-simulated]')).not.toBeNull()
    expect(server.get).toHaveBeenCalledWith('/emergency/OPD-LECPT6RK/timeline')
    const steps = screen.getByRole('region', { name: 'Journey' })
    expect(within(steps).getAllByRole('listitem')).toHaveLength(3)
    expect(within(steps).getByText(/after 89 s/)).toBeInTheDocument()
  })

  it('says why there is no comparison for a live visit', async () => {
    renderPage('/emergencies?visit=OPD-LECPT6RK')
    server.get.mockImplementation((path: string) =>
      Promise.resolve(path.startsWith('/emergency/cases') ? BOARD : { ...TIMELINE, comparison: null, comparison_note: 'live visit: not in the data pack' }),
    )
    await act(async () => {
      await userEvent.click(await screen.findByRole('button', { name: /OPD-SEEN0001/ }))
    })
    expect(await screen.findByText('live visit: not in the data pack')).toBeInTheDocument()
  })

  it('replays the steps at 10x', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    renderPage('/emergencies?visit=OPD-LECPT6RK')
    const steps = await screen.findByRole('region', { name: 'Journey' })
    await act(async () => screen.getByRole('button', { name: 'Replay' }).click())
    expect(within(steps).queryAllByRole('listitem').length).toBeLessThan(3)
    for (let i = 0; i < 4; i++) await act(async () => void vi.advanceTimersByTime(3000)) // one step per timer
    expect(within(steps).getAllByRole('listitem')).toHaveLength(3)
    vi.useRealTimers()
  })
})

describe('replay timing', () => {
  it('plays gaps at 10x, with a floor and a cap', () => {
    const events = TIMELINE.events
    expect(stepDelay(events, 0)).toBe(0)
    expect(stepDelay(events, 1)).toBe(250) // same minute: the floor
    expect(stepDelay(events, 2)).toBe(3000) // 1.5 min / 10 = 9 s, capped
    expect(stepDelay([ev('arrived', '', 0, ''), ev('alert_acked', '', 0.25, '')], 1)).toBe(1500)
  })
})
