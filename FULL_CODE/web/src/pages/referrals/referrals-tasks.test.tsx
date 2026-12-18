import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { getResponse } from 'msw'
import { MemoryRouter } from 'react-router'
import type { Referral } from '@/api/features/l2-referrals'
import { handlers as referralHandlers } from '@/mocks/features/l2-referrals'
import { handlers as taskHandlers } from '@/mocks/features/l2-tasks'
import { TaskInbox } from '@/pages/tasks/TaskInbox'
import { VisitNotes } from '@/pages/tasks/VisitNotes'
import { ReferralCard } from './ReferralCard'

vi.mock('@/api/feed', () => ({ useFeed: () => undefined }))

const sent: { path: string; body: unknown }[] = []
const handlers = [...referralHandlers, ...taskHandlers]
const call = async (path: string, body?: unknown) => {
  const init = body === undefined ? undefined : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
  return getResponse(handlers, new Request(new URL(path, 'http://localhost'), init))
}

beforeEach(() => {
  sent.length = 0
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = new Request(new URL(String(input), 'http://localhost'), init)
    if (request.method === 'POST') sent.push({ path: new URL(request.url).pathname, body: init?.body ? JSON.parse(String(init.body)) : null })
    return (await getResponse(handlers, request)) ?? new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
})
afterEach(() => vi.unstubAllGlobals())

const wrap = (ui: React.ReactNode) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )

const CHECKS = ['identity_checked', 'handover_given', 'escort_arranged']
const base: Referral = {
  id: 7, visit_id: 'V1', token: 47, from_department: 'General Medicine', to_department: 'Cardiology', urgency: 'urgent',
  reason: 'ECG changes', note: 'C/O chest pain\nReason for referral: ECG changes', status: 'acknowledged', created_at: '2026-08-25T10:00:00',
  updated_at: '2026-08-25T10:02:00', age_min: 3, ack_overdue: false, checklist: {}, history: [], simulated: true,
}

describe('referral card', () => {
  it('keeps Patient sent disabled until every checklist item is ticked', async () => {
    wrap(<ReferralCard referral={base} checklist={CHECKS} ackWarnMin={15} />)
    const sendBtn = screen.getByRole('button', { name: 'Patient sent' })
    expect(sendBtn).toBeDisabled()
    expect(screen.getByText('Tick every item before Patient sent.')).toBeInTheDocument()
    fireEvent.click(screen.getByLabelText('Identity checked (token and age)'))
    fireEvent.click(screen.getByLabelText('Handover given'))
    expect(sendBtn).toBeDisabled()
    fireEvent.click(screen.getByLabelText('Escort arranged'))
    expect(sendBtn).toBeEnabled()
    fireEvent.click(sendBtn)
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent.at(-1)).toEqual({ path: '/api/referrals/7/status', body: { status: 'completed', role: 'nurse', checklist: { identity_checked: true, handover_given: true, escort_arranged: true } } })
  })

  it('highlights a referral not acknowledged in time and needs a reason to reject', () => {
    wrap(<ReferralCard referral={{ ...base, status: 'sent', ack_overdue: true, age_min: 18 }} checklist={CHECKS} ackWarnMin={15} />)
    expect(screen.getByRole('status')).toHaveTextContent('Not acknowledged after 15 min')
    expect(screen.queryByRole('button', { name: 'Patient sent' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Reject' }))
    const submit = screen.getByRole('button', { name: 'Reject' })
    expect(submit).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Reason for rejecting'), { target: { value: 'no slot today' } })
    expect(submit).toBeEnabled()
  })
})

describe('task inbox', () => {
  it('lists overdue first with the right labels and links a re-check to the console', async () => {
    await call('/api/tasks', { visit_id: 'V1', type: 'recheck', to_role: 'nurse', note: 'Re-check vitals requested by the doctor (Room 1)', role: 'doctor' })
    await call('/api/tasks', { visit_id: 'V2', type: 'escort', to_role: 'nurse', due_min: 0, role: 'doctor' })
    await call('/api/tasks', { visit_id: 'V3', type: 'bring_report', to_role: 'doctor', role: 'nurse' })
    wrap(<TaskInbox />)
    const rows = await screen.findAllByTestId('l2-task')
    expect(rows.map((r) => within(r).getByText(/^(Re-check vitals|Escort|Bring report)$/).textContent)).toEqual(['Escort', 'Re-check vitals'])
    expect(within(rows[0]!).getByText(/^due in 0 min|^overdue/)).toBeInTheDocument()
    expect(within(rows[1]!).getByText('due in 15 min')).toBeInTheDocument()
    expect(within(rows[1]!).getByRole('link', { name: 'Re-check in the console' })).toHaveAttribute('href', '/console?load=V1&recheck=1')
    fireEvent.click(within(rows[1]!).getByRole('button', { name: 'Done' }))
    await waitFor(() => expect(screen.getAllByTestId('l2-task')).toHaveLength(1))
  })
})

describe('visit notes', () => {
  it('posts a note and shows the thread', async () => {
    wrap(<VisitNotes visitId="V9" role="doctor" />)
    expect(await screen.findByText('No notes yet.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('A short note for the team…'), { target: { value: 'Please repeat BP' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add note' }))
    expect(await screen.findByText('Please repeat BP')).toBeInTheDocument()
    expect(sent.at(-1)).toEqual({ path: '/api/visits/V9/notes', body: { text: 'Please repeat BP', role: 'doctor' } })
  })
})
