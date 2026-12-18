import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { AlertList, AlertView } from '@/api/features/l1-alerts'
import type { FeedEvent } from '@/api/feed'
import { useUi } from '@/store/ui'
import AlertOverlay from './l1-alerts'

const server = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), feed: [] as Array<(e: FeedEvent) => void> }))
vi.mock('@/api/client', () => ({ get: server.get, post: server.post, USE_MOCKS: false, ApiError: class extends Error {} }))
vi.mock('@/api/feed', () => ({ useFeed: (fn: (e: FeedEvent) => void) => void server.feed.push(fn) }))

const ALERT: AlertView = {
  id: 7, visit_id: 'OPD-4SS70U83', level: '2', severity: 'high', status: 'open', raised_at: '2026-08-25T10:42:00',
  deadline: '2026-08-25T10:44:00', timeout_s: 120, escalate_to: 'doctor on duty', acked_at: null, acked_role: '', ack_s: null,
  escalated_at: null, simulated: false, red_flags: ['RF_CHEST_PAIN_CARDIAC'], department: 'Emergency/Casualty', remaining_s: 95,
}
const list = (alerts: AlertView[]): AlertList => ({ now: '2026-08-25T10:42:25', alerts })

function renderOverlay() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <AlertOverlay />
    </QueryClientProvider>,
  )
}

describe('alert overlay', () => {
  beforeEach(() => {
    server.feed.length = 0
    useUi.setState({ role: 'doctor', lang: 'en' })
  })
  afterEach(() => vi.resetAllMocks())

  it('shows an alert raised on the feed, with its countdown, and acknowledges as the current role', async () => {
    server.get.mockResolvedValueOnce(list([])).mockResolvedValue(list([ALERT]))
    server.post.mockResolvedValue({ ...ALERT, status: 'acked' })
    renderOverlay()
    await waitFor(() => expect(server.get).toHaveBeenCalledTimes(1))
    expect(screen.queryByRole('alert')).toBeNull()

    act(() => server.feed.forEach((fn) => fn({ type: 'alerts.raised', alert: ALERT })))
    const card = await screen.findByRole('alert')
    expect(card).toHaveTextContent('OPD-4SS70U83')
    expect(card).toHaveTextContent('RF_CHEST_PAIN_CARDIAC')
    expect(card).toHaveTextContent('Escalates in 1:35')

    await userEvent.click(screen.getByRole('button', { name: 'Acknowledge' }))
    expect(server.post).toHaveBeenCalledWith('/alerts/7/ack', { role: 'doctor' })
  })

  it('turns an escalated alert into a red bar naming who it went to', async () => {
    server.get.mockResolvedValue(list([{ ...ALERT, status: 'escalated', remaining_s: null, escalated_at: '2026-08-25T10:44:00' }]))
    renderOverlay()
    expect(await screen.findByText(/Escalated to doctor on duty/)).toBeInTheDocument()
  })

  it('remembers mute', async () => {
    localStorage.removeItem('nexus.alerts.muted')
    server.get.mockResolvedValue(list([ALERT]))
    renderOverlay()
    await userEvent.click(await screen.findByRole('button', { name: 'Mute alert sound' }))
    expect(localStorage.getItem('nexus.alerts.muted')).toBe('1')
    expect(screen.getByRole('button', { name: 'Turn alert sound on' })).toHaveAttribute('aria-pressed', 'true')
  })
})
