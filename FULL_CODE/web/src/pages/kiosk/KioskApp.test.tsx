import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { getResponse } from 'msw'
import { handlers } from '@/mocks/features/l2-kiosk'
import { KioskApp } from './KioskApp'

/** Every request the kiosk makes, answered by the real MSW mock handlers. */
const requests: { method: string; path: string; body: unknown }[] = []

beforeEach(() => {
  requests.length = 0
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = new Request(new URL(String(input), 'http://localhost'), init)
    const body: unknown = init?.body ? JSON.parse(String(init.body)) : null
    requests.push({ method: request.method, path: new URL(request.url).pathname, body })
    return (await getResponse(handlers, request)) ?? new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 })
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const renderKiosk = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <KioskApp />
    </QueryClientProvider>,
  )

const tap = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const typeAge = (digits: string) => {
  for (const d of digits) tap(d)
}

describe('kiosk', () => {
  it('walks a Telugu patient through to a code and never triages', async () => {
    renderKiosk()
    tap('తెలుగు')
    expect(screen.getByRole('heading', { name: 'రోగి వయస్సు ఎంత?' })).toBeInTheDocument()
    typeAge('58')
    expect(screen.getByLabelText('రోగి వయస్సు ఎంత?')).toHaveTextContent('58')
    tap('తరువాత')
    fireEvent.click(await screen.findByRole('button', { name: 'పురుషుడు' }))
    tap('కుటుంబ సభ్యులు / సహాయకులు')
    fireEvent.click(screen.getByRole('button', { name: /జ్వరం/ }))
    fireEvent.click(screen.getByRole('button', { name: /దగ్గు/ }))
    expect(screen.getByRole('button', { name: /జ్వరం/ })).toHaveAttribute('aria-pressed', 'true')
    tap('తరువాత')
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'since 3 days' } })
    tap('తరువాత')
    fireEvent.click(screen.getByRole('checkbox'))
    tap('పూర్తి చేయండి')

    expect(await screen.findByTestId('kiosk-code')).toHaveTextContent(/^K-\d+$/)
    expect(screen.getByText('దయచేసి వేచి ఉండండి. నర్సు మీ నాడి మరియు బీపీ చూస్తారు.')).toBeInTheDocument()
    const post = requests.find((r) => r.method === 'POST' && r.path === '/api/kiosk/drafts')
    expect(post?.body).toEqual({ lang: 'te', age_years: 58, sex: 'M', speaker: 'family', problems: ['fever', 'cough'], other_text: 'since 3 days', consent: true })
    expect(requests.map((r) => r.path)).not.toContain('/api/triage')
    expect(requests.every((r) => r.path.startsWith('/api/kiosk/'))).toBe(true)
    expect(screen.queryByText(/Level|స్థాయి/)).toBeNull()
  })

  it('an urgent chip sends the patient to the nurse desk at once', async () => {
    renderKiosk()
    tap('English')
    typeAge('61')
    tap('Next')
    fireEvent.click(await screen.findByRole('button', { name: 'Male' }))
    tap('I am the patient')
    fireEvent.click(screen.getByRole('button', { name: /Chest pain/ }))
    expect(screen.getByRole('alert')).toHaveTextContent('Go to the nurse desk now')
    expect(await screen.findByTestId('kiosk-code')).toHaveTextContent(/^K-\d+$/)
    const post = requests.find((r) => r.method === 'POST' && r.path === '/api/kiosk/drafts')
    expect(post?.body).toMatchObject({ lang: 'en', age_years: 61, problems: ['chest_pain'] })
    expect(requests.map((r) => r.path)).not.toContain('/api/triage')
  })

  it('a non-urgent chip does not interrupt, and the age pad refuses over 120', async () => {
    renderKiosk()
    tap('हिन्दी')
    typeAge('130')
    expect(screen.getByText('कृपया 120 तक की उम्र डालें')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'आगे' })).toBeDisabled()
    tap('मिटाएँ')
    typeAge('7')
    tap('आगे')
    fireEvent.click(await screen.findByRole('button', { name: 'महिला' }))
    tap('मैं ही मरीज़ हूँ')
    fireEvent.click(screen.getByRole('button', { name: /बुखार/ }))
    expect(screen.queryByRole('alert')).toBeNull()
    expect(requests.some((r) => r.method === 'POST')).toBe(false)
  })

  it('starts over after idle_reset_s without a touch', async () => {
    renderKiosk()
    await screen.findByRole('button', { name: 'English' })
    vi.useFakeTimers()
    tap('English')
    typeAge('4')
    act(() => vi.advanceTimersByTime(59_000))
    expect(screen.getByRole('heading', { name: 'How old is the patient?' })).toBeInTheDocument()
    act(() => vi.advanceTimersByTime(1_500))
    expect(screen.getByRole('button', { name: 'English' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'How old is the patient?' })).toBeNull()
  })
})
