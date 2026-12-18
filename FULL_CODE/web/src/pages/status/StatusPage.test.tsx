import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { getResponse, http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import type { PatientStatus } from '@/api/features/l2-status'
import { StatusPage } from './StatusPage'

const base: PatientStatus = {
  token: 47, date: '2026-08-25', state: 'waiting', people_ahead: 14, wait: { p10: 8.2, p50: 12.4, p90: 17.6 }, room: '',
  missed_count: 0, now_calling: [{ token: 41, room: 'Room 2', called_at: '2026-08-25T10:02:00' }], department: null,
  directions: null, feedback_open: false, delay_reasons: [], poll_s: 10, updated_at: '2026-08-25T10:03:00',
}
let current: PatientStatus | null = base
const posted: unknown[] = []
const handlers = [
  http.get('*/api/status/:token', () => (current ? HttpResponse.json(current) : HttpResponse.json({ detail: 'no token' }, { status: 404 }))),
  http.post('*/api/status/:token/feedback', async ({ request }) => {
    posted.push(await request.json())
    if (current) current = { ...current, feedback_open: false } // the refetch after sending sees it closed
    return HttpResponse.json({ id: 1, created_at: '2026-08-25T11:00:00' })
  }),
]

beforeEach(() => {
  current = base
  posted.length = 0
  localStorage.clear()
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit) =>
    (await getResponse(handlers, new Request(new URL(String(input), 'http://localhost'), init))) ?? new Response('{}', { status: 404 }))
})
afterEach(() => vi.unstubAllGlobals())

const page = (path = '/status/47?lang=en') =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/status/:token" element={<StatusPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )

describe('patient status page', () => {
  it('shows people ahead, the wait band and now calling, and no clinical words', async () => {
    page()
    expect(await screen.findByTestId('status-token')).toHaveTextContent('Token 47')
    expect(screen.getByText('About 14 people ahead of you')).toBeInTheDocument()
    expect(screen.getByTestId('status-wait')).toHaveTextContent('Expected wait about 12 min (8–18 min)')
    expect(screen.getByText('Token 41 → Room 2')).toBeInTheDocument()
    expect(screen.getByText('If you feel worse, tell the nurse now.')).toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(/Level|RF_|complaint/i)
    expect(screen.queryByTestId('status-directions')).toBeNull()
  })

  it('switches language and remembers it', async () => {
    page()
    await screen.findByTestId('status-token')
    fireEvent.click(screen.getByRole('radio', { name: 'తెలుగు' }))
    expect(screen.getByTestId('status-token')).toHaveTextContent('టోకెన్ 47')
    expect(screen.getByText('మీ ముందు సుమారు 14 మంది')).toBeInTheDocument()
    expect(localStorage.getItem('nexus-status-lang')).toBe('te')
  })

  it('tells a called patient where to go, and shows directions once accepted', async () => {
    current = { ...base, state: 'called', room: 'Room 2', people_ahead: null, wait: null, department: 'Dental',
      directions: { room: 'OPD 15', floor: 3, en: 'Third floor, near the stairs', te: 'మూడో అంతస్తు', hi: 'तीसरी मंज़िल' } }
    page()
    expect(await screen.findByRole('alert')).toHaveTextContent('Go to Room 2 now')
    expect(screen.getByTestId('status-directions')).toHaveTextContent('most likely go to Dental')
    expect(screen.getByTestId('status-directions')).toHaveTextContent('OPD 15 · Third floor, near the stairs')
  })

  it('asks a missed patient to come to the desk', async () => {
    current = { ...base, state: 'missed', missed_count: 1 }
    page()
    expect(await screen.findByRole('alert')).toHaveTextContent('You were called but not found. Please come to the desk.')
  })

  it('takes feedback after the visit', async () => {
    current = { ...base, state: 'seen', people_ahead: null, wait: null, feedback_open: true }
    page()
    expect(await screen.findByText('Your consultation is complete.')).toBeInTheDocument()
    const send = screen.getByRole('button', { name: 'Send' })
    expect(send).toBeDisabled()
    const happy = screen.getAllByRole('button', { name: 'Happy' })
    fireEvent.click(happy[0]!)
    fireEvent.click(screen.getAllByRole('button', { name: 'Okay' })[1]!)
    fireEvent.click(happy[2]!)
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(send)
    expect(await screen.findByText('Thank you for your feedback.')).toBeInTheDocument()
    expect(posted).toEqual([{ wait: 3, staff: 2, clear: 3, comment: '', complaint: true, lang: 'en' }])
  })

  it('says so for an unknown token, and /status/find asks for one', async () => {
    current = null
    page('/status/999?lang=en')
    expect(await screen.findByRole('alert')).toHaveTextContent('We could not find token 999 for today.')
  })

  it('/status/find asks for the token number', async () => {
    page('/status/find?lang=en')
    fireEvent.change(screen.getByLabelText('Enter your token number'), { target: { value: '47a' } })
    expect(screen.getByLabelText('Enter your token number')).toHaveValue('47')
    fireEvent.click(screen.getByRole('button', { name: 'Show my status' }))
    await waitFor(() => expect(screen.getByTestId('status-token')).toHaveTextContent('Token 47'))
  })
})

describe('status page delay reasons (F34)', () => {
  it('says why the wait is long, in the chosen language', async () => {
    current = { ...base, delay_reasons: [
      { code: 'emergencies_ahead', n: 3, usual: null, weekday: null, hour: null, room: '', simulated: false },
      { code: 'busier_than_usual', n: 40, usual: 20, weekday: 0, hour: 10, room: '', simulated: false },
      { code: 'room_on_break', n: null, usual: null, weekday: null, hour: null, room: 'Room 2', simulated: true },
    ] }
    page('/status/47?lang=en')
    const box = await screen.findByTestId('status-reasons')
    expect(box).toHaveTextContent('3 emergency patients arrived after you and are seen first')
    expect(box).toHaveTextContent('Busier than a usual Monday at 10:00')
    expect(box).toHaveTextContent('Room 2 doctor is on a short break')
    fireEvent.click(screen.getByRole('radio', { name: 'हिन्दी' }))
    expect(screen.getByTestId('status-reasons')).toHaveTextContent('सामान्य सोमवार 10:00 बजे से ज़्यादा भीड़')
  })

  it('shows no reasons block when there are none', async () => {
    page()
    await screen.findByTestId('status-token')
    expect(screen.queryByTestId('status-reasons')).toBeNull()
  })
})
