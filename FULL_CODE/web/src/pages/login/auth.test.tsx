import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse, getResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import { getSession, setSession } from '@/api/features/l2-auth-token'
import L2Session from '@/components/slots/overlay/l2-session'
import { useUi } from '@/store/ui'
import { LoginForm } from './LoginForm'

const sent: { path: string; auth: string | null; body: unknown }[] = []
const state = { enabled: true, signedIn: false, expires: '' }

const handlers = [
  http.get('*/api/auth/me', () =>
    HttpResponse.json({ enabled: state.enabled, signed_in: state.signedIn, name: state.signedIn ? 'Asha' : '', role: state.signedIn ? 'doctor' : null, expires_at: state.signedIn ? state.expires : null, idle_timeout_min: 15, warn_before_min: 2 }),
  ),
  http.post('*/api/auth/login', async ({ request }) => {
    const body = (await request.json()) as { pin: string; role: string; name: string }
    if (body.pin !== '7390') return HttpResponse.json({ detail: 'wrong name, role or PIN' }, { status: 401 })
    state.signedIn = true
    return HttpResponse.json({ token: 'tok-1', name: body.name, role: body.role, expires_at: state.expires })
  }),
  http.post('*/api/auth/ping', () => {
    state.expires = new Date(Date.now() + 15 * 60_000).toISOString()
    return HttpResponse.json({ enabled: true, signed_in: true, name: 'Asha', role: 'doctor', expires_at: state.expires, idle_timeout_min: 15, warn_before_min: 2 })
  }),
]

beforeEach(() => {
  sent.length = 0
  Object.assign(state, { enabled: true, signedIn: false, expires: new Date(Date.now() + 15 * 60_000).toISOString() })
  setSession(null)
  useUi.setState({ role: 'nurse' })
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = new Request(new URL(String(input), 'http://localhost'), init)
    sent.push({ path: new URL(request.url).pathname, auth: request.headers.get('authorization'), body: init?.body ? JSON.parse(String(init.body)) : null })
    return (await getResponse(handlers, request)) ?? new Response('{}', { status: 404 })
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
  setSession(null)
})

const app = (path: string, page: React.ReactNode) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/login" element={<LoginForm />} />
          <Route path="*" element={<><p>app page</p>{page}</>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )

describe('F18 sign-in', () => {
  it('signs in, stores the token, sends it as a Bearer header and sets the UI role', async () => {
    app('/login?next=/doctor', null)
    fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Asha' } })
    fireEvent.click(screen.getByRole('radio', { name: 'Doctor' }))
    fireEvent.change(screen.getByLabelText('PIN'), { target: { value: '1111' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong name, role or PIN.')
    expect(getSession()).toBeNull()
    expect(screen.getByLabelText('PIN')).toHaveValue('')

    fireEvent.change(screen.getByLabelText('PIN'), { target: { value: '7390' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('app page')).toBeInTheDocument()
    expect(getSession()).toMatchObject({ token: 'tok-1', name: 'Asha', role: 'doctor' })
    expect(useUi.getState().role).toBe('doctor')
    const { request } = await import('@/api/client')
    await request('/auth/me')
    expect(sent.at(-1)?.auth).toBe('Bearer tok-1')
  })

  it('sends a signed-out tab to /login when sign-in is on', async () => {
    app('/queue', <L2Session />)
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('stays put when sign-in is off', async () => {
    state.enabled = false
    app('/queue', <L2Session />)
    await waitFor(() => expect(sent.some((s) => s.path === '/api/auth/me')).toBe(true))
    expect(screen.getByText('app page')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Sign in' })).toBeNull()
  })

  it('warns 2 minutes before the idle timeout and Stay signed in pings', async () => {
    state.signedIn = true
    state.expires = new Date(Date.now() + 90_000).toISOString()
    setSession({ token: 'tok-1', name: 'Asha', role: 'doctor', expires_at: state.expires })
    app('/queue', <L2Session />)
    const warning = await screen.findByTestId('l2-session-warning')
    expect(warning).toHaveTextContent('Session ends in 2 min without activity.')
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Stay signed in' })))
    await waitFor(() => expect(screen.queryByTestId('l2-session-warning')).toBeNull())
    expect(sent.filter((s) => s.path === '/api/auth/ping').length).toBeGreaterThanOrEqual(1)
    expect(Date.parse(getSession()?.expires_at ?? '') - Date.now()).toBeGreaterThan(14 * 60_000)
  })

  it('a session the server ended goes back to /login as expired', async () => {
    setSession({ token: 'old', name: 'Asha', role: 'doctor', expires_at: new Date(Date.now() + 60_000).toISOString() })
    app('/queue', <L2Session />)
    expect(await screen.findByText(/Your session ended/)).toBeInTheDocument()
    expect(getSession()).toBeNull()
  })
})
