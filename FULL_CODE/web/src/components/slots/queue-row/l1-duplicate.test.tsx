import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { duplicateOf, respell, type Duplicate } from '@/api/features/l1-duplicates'
import type { QueueItem, TriageRequest } from '@/api/types'
import { DemoMenu } from '@/pages/console/DemoMenu'
import { useUi } from '@/store/ui'
import QueueRowDuplicate from './l1-duplicate'

const server = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock('@/api/client', () => ({ get: server.get, post: server.post, USE_MOCKS: false, ApiError: class extends Error {} }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), message: vi.fn() } }))

const DUP: Duplicate = {
  id: 7, visit_id: 'OPD-DUPB0002', other_id: 'OPD-DUPA0001', score: 0.91, minutes_apart: 12, status: 'open',
  reasons: ['same sex (M)', 'age 34 and 35 (within 1 y)', 'complaint similarity 0.91', 'arrived 12 min apart'],
  created_at: '2026-08-10T10:12:00', decided_at: null, decided_role: '', kept: null, heuristic: true,
}

function renderRow(visitId: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <QueueRowDuplicate item={{ visit_id: visitId } as QueueItem} />
    </QueryClientProvider>,
  )
}

describe('duplicate badge', () => {
  beforeEach(() => useUi.setState({ lang: 'en', role: 'nurse' }))
  afterEach(() => vi.resetAllMocks())

  it('shows on both rows of the pair, naming the other visit, and says it is a heuristic', async () => {
    server.get.mockResolvedValue([DUP])
    renderRow('OPD-DUPA0001')
    expect(await screen.findByText('Possible duplicate of OPD-DUPB0002')).toHaveAttribute('title', expect.stringContaining('Heuristic'))
    expect(server.get).toHaveBeenCalledWith('/duplicates?status=open')
  })

  it('sends the decision with the current role', async () => {
    const user = userEvent.setup()
    useUi.setState({ role: 'doctor' })
    server.get.mockResolvedValueOnce([DUP]).mockResolvedValue([]) // decided: gone after the refetch
    server.post.mockResolvedValue({ ...DUP, status: 'same_patient', kept: 'OPD-DUPA0001' })
    renderRow('OPD-DUPB0002')
    await screen.findByText('Possible duplicate of OPD-DUPA0001')
    await user.click(screen.getByRole('button', { name: 'Same patient' }))
    await waitFor(() => expect(server.post).toHaveBeenCalledWith('/duplicates/7', { decision: 'same_patient', role: 'doctor' }))
    await waitFor(() => expect(screen.queryByText(/Possible duplicate/)).toBeNull())
  })

  it('shows nothing for a row without an open suspicion', async () => {
    server.get.mockResolvedValue([DUP])
    const { container } = renderRow('OPD-OTHER001')
    await waitFor(() => expect(server.get).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })
})

describe('inject duplicate (simulated)', () => {
  beforeEach(() => useUi.setState({ lang: 'en' }))

  it('respells the complaint a little and makes a new visit', () => {
    expect(respell('bukhar hai 4 din se, body pain')).toBe('buukhar hai 4 din se bdoy pain')
    const last = { visit_id: 'OPD-DUPA0001', arrival_ts: '2026-08-10T10:00:00', age_years: 34, sex: 'M', arrival_mode: 'walk-in', chief_complaint: 'bukhar hai 4 din se, body pain', source: 'recheck' } as TriageRequest
    const copy = duplicateOf(last)
    expect(copy).not.toHaveProperty('visit_id')
    expect(copy).not.toHaveProperty('arrival_ts')
    expect(copy).toMatchObject({ age_years: 34, sex: 'M', source: 'console', chief_complaint: 'buukhar hai 4 din se bdoy pain' })
  })

  it('is a simulated item in the demo menu, disabled until a case was triaged', async () => {
    const user = userEvent.setup()
    const onInject = vi.fn()
    const { rerender } = render(<DemoMenu cases={[]} onPick={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: /Demo cases/i }))
    expect(screen.getByRole('button', { name: /Inject duplicate/ })).toBeDisabled()
    rerender(<DemoMenu cases={[]} onPick={vi.fn()} onInjectDuplicate={onInject} />)
    const item = screen.getByRole('button', { name: /Inject duplicate/ })
    expect(item.querySelector('[data-simulated]')).not.toBeNull()
    await user.click(item)
    expect(onInject).toHaveBeenCalledOnce()
  })
})
