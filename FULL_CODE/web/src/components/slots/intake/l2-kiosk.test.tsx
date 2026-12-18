import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { getResponse } from 'msw'
import { handlers } from '@/mocks/features/l2-kiosk'
import L2KioskDrafts from './l2-kiosk'

vi.mock('@/api/feed', () => ({ useFeed: () => undefined }))

const call = async (path: string, body?: unknown) => {
  const init = body === undefined ? undefined : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
  const res = await getResponse(handlers, new Request(new URL(path, 'http://localhost'), init))
  return res
}

beforeEach(() => {
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit) =>
    (await getResponse(handlers, new Request(new URL(String(input), 'http://localhost'), init))) ?? new Response('{}', { status: 404 }))
})
afterEach(() => vi.unstubAllGlobals())

describe('intake l2-kiosk', () => {
  it('loads a draft into the form with empty vitals ringed, and the draft leaves the list', async () => {
    await call('/api/kiosk/drafts', { lang: 'en', age_years: 34, sex: 'F', speaker: 'family', problems: ['fever'], other_text: 'since 2 days', consent: true })
    const load = vi.fn()
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <L2KioskDrafts getValues={() => null} load={load} />
      </QueryClientProvider>,
    )
    fireEvent.click(await screen.findByRole('button', { name: /Kiosk drafts \(1\)/ }))
    expect(screen.getByText('Fever')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Load' }))
    await waitFor(() => expect(load).toHaveBeenCalledTimes(1))
    const [values, options] = load.mock.calls[0] as [Record<string, string>, { check: string[] }]
    expect(values).toMatchObject({ age_years: '34', sex: 'F', arrival_mode: 'brought by family', chief_complaint: 'fever; since 2 days', bp_systolic: '', pulse_bpm: '', spo2_pct: '' })
    expect(options.check).toEqual(['arrival_mode', 'bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct'])
    const open = (await (await call('/api/kiosk/drafts?status=open'))?.json()) as unknown[]
    expect(open).toEqual([])
  })
})
