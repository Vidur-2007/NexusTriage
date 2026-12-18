import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { getResponse, http, HttpResponse } from 'msw'
import { getConsent, setConsent } from '@/api/features/l2-consent'
import type { TriageResult } from '@/api/types'
import L2ConsentTick from '@/components/slots/intake/l2-consent'
import L2ConsentRecord from '@/components/slots/result/l2-consent'
import { KioskFaq } from '@/pages/kiosk/KioskFaq'
import { handlers as kioskHandlers } from '@/mocks/features/l2-kiosk'
import { PrintSlip } from '@/pages/status/PrintSlip'
import { LargeTextToggle } from './LargeTextToggle'

const posted: unknown[] = []
const handlers = [...kioskHandlers, http.post('*/api/consent', async ({ request }) => {
  const body = (await request.json()) as { given: boolean }
  posted.push(body)
  return HttpResponse.json({ ...body, source: 'console', role: 'nurse', at: '' })
})]
beforeEach(() => {
  posted.length = 0
  vi.stubGlobal('fetch', async (input: RequestInfo | URL, init?: RequestInit) =>
    (await getResponse(handlers, new Request(new URL(String(input), 'http://localhost'), init))) ?? new Response('{}', { status: 404 }))
})
afterEach(() => vi.unstubAllGlobals())
const wrap = (ui: React.ReactNode) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>)

describe('T5', () => {
  it('Large text sets the root font to 120% and back', () => {
    render(<LargeTextToggle />)
    const btn = screen.getByRole('button', { name: 'Large text' })
    fireEvent.click(btn)
    expect(btn).toHaveAttribute('aria-pressed', 'true')
    expect(document.documentElement.style.fontSize).toBe('120%')
    fireEvent.click(btn)
    expect(document.documentElement.style.fontSize).toBe('')
  })

  it('records the console consent tick for the triaged visit, then resets it', async () => {
    render(<L2ConsentTick />)
    fireEvent.click(screen.getByLabelText('Patient agreed to digital triage support'))
    expect(getConsent()).toBe(true)
    wrap(<L2ConsentRecord result={{ visit_id: 'V1' } as TriageResult} />)
    expect(await screen.findByTestId('l2-consent-recorded')).toHaveTextContent('Consent recorded: agreed')
    expect(posted).toEqual([{ visit_id: 'V1', given: true, role: 'nurse' }])
    expect(getConsent()).toBe(false)
    setConsent(false)
  })

  it('kiosk Questions show the OPD hours and simulated locations', async () => {
    const close = vi.fn()
    wrap(<KioskFaq lang="en" speech={false} onClose={close} />)
    fireEvent.click(await screen.findByRole('button', { name: 'When is the OPD open?' }))
    expect(screen.getByText(/08:00 to 14:00, Monday to Saturday/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Where is each department?' }))
    expect(screen.getByRole('rowheader', { name: 'Dental' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(close).toHaveBeenCalled()
  })

  it('the 58 mm token has the number, a QR code and the line in three languages', async () => {
    render(<PrintSlip token={47} date="2026-08-25" auto={false} />)
    const slip = screen.getByTestId('print-slip')
    expect(slip).toHaveTextContent('47')
    expect(slip).toHaveTextContent('Please wait. Your token will be called on the screen.')
    expect(slip).toHaveTextContent('आपका टोकन स्क्रीन पर बुलाया जाएगा')
    expect(slip).toHaveTextContent('మీ టోకెన్‌ను స్క్రీన్‌పై పిలుస్తారు')
    await waitFor(() => expect(screen.getByAltText('Scan to follow your token').getAttribute('data-url')).toMatch(/\/status\/47$/))
  })
})
