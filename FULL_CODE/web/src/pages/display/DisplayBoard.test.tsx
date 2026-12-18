import { act, render, renderHook, screen } from '@testing-library/react'
import type { DisplayPayload } from '@/api/features/l2-tokens'
import { roomLabel, tr } from '@/api/features/l2-tokens'
import { DisplayView } from './DisplayBoard'
import { useRotatingLang } from './displayHooks'

const payload: DisplayPayload = {
  now_calling: [
    { token: 47, room: 'Room 2', called_at: '2026-08-25T10:02:00' },
    { token: 45, room: 'Room 1', called_at: '2026-08-25T10:00:00' },
  ],
  next_tokens: [12, 4, 15],
  waiting: 23,
  missed: [],
  typical_wait_min: 9.4,
  rotate_languages_s: 8,
  announce: true,
  updated_at: '2026-08-25T10:02:05',
}
const now = new Date(2026, 7, 25, 10, 2, 7)

describe('DisplayView', () => {
  it('shows the calls, the next tokens, the wait and the clock in English', () => {
    render(<DisplayView payload={payload} lang="en" now={now} stale={false} />)
    expect(screen.getByText('Now calling')).toBeInTheDocument()
    expect(screen.getByText('Token 47')).toBeInTheDocument()
    expect(screen.getByText('→ Room 2')).toBeInTheDocument()
    expect(screen.getByText('15')).toBeInTheDocument()
    expect(screen.getByText(/23 waiting · Typical wait about 9 min/)).toBeInTheDocument()
    expect(screen.getByLabelText('clock')).toHaveTextContent('10:02:07')
  })

  it('switches the call text to Telugu and Hindi but keeps the safety line in all three', () => {
    const { rerender } = render(<DisplayView payload={payload} lang="te" now={now} stale={false} />)
    expect(screen.getByText(tr('te', 'f.tokens.nowCalling'))).toBeInTheDocument()
    expect(screen.getByText(`→ ${roomLabel('te', 'Room 2')}`)).toBeInTheDocument()
    rerender(<DisplayView payload={payload} lang="hi" now={now} stale={false} />)
    expect(screen.getByText('टोकन 47')).toBeInTheDocument()
    for (const l of ['en', 'te', 'hi'] as const) {
      expect(screen.getByText(tr(l, 'f.tokens.emergencyFirst'))).toBeInTheDocument()
    }
  })

  it('never renders clinical text', () => {
    render(<DisplayView payload={payload} lang="en" now={now} stale={false} />)
    const text = screen.getByTestId('display').textContent ?? ''
    expect(text).not.toMatch(/Level|RF_|Emergency\/Casualty|ABSTAIN/)
  })

  it('asks people to wait when nobody has been called, and flags a stale screen', () => {
    render(<DisplayView payload={{ ...payload, now_calling: [] }} lang="en" now={now} stale />)
    expect(screen.getByText('Please wait for your token to be called')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('not updating')
  })
})

describe('useRotatingLang', () => {
  it('rotates en → te → hi every rotate_languages_s seconds', () => {
    vi.useFakeTimers()
    const { result } = renderHook(() => useRotatingLang(8))
    expect(result.current).toBe('en')
    act(() => void vi.advanceTimersByTime(8000))
    expect(result.current).toBe('te')
    act(() => void vi.advanceTimersByTime(8000))
    expect(result.current).toBe('hi')
    act(() => void vi.advanceTimersByTime(8000))
    expect(result.current).toBe('en')
    vi.useRealTimers()
  })
})

describe('DisplayView F30/F31', () => {
  it('shows missed tokens and a QR code to the status page', async () => {
    render(<DisplayView payload={{ ...payload, missed: [47, 12] }} lang="en" now={now} stale={false} />)
    const missed = screen.getByTestId('display-missed')
    expect(missed).toHaveTextContent('Token 47 missed, please come to the desk')
    expect(missed).toHaveTextContent('Token 12 missed, please come to the desk')
    const qr = await screen.findByAltText('Scan to follow your token on your phone')
    expect(qr.getAttribute('data-url')).toMatch(/\/status\/find$/)
    expect(qr.getAttribute('src')).toMatch(/^data:image\/png;base64,/)
  })

  it('has no missed block when nobody missed', () => {
    render(<DisplayView payload={payload} lang="te" now={now} stale={false} />)
    expect(screen.queryByTestId('display-missed')).toBeNull()
  })
})
