import { act, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import type { SpeechRecognitionLike } from '@/api/features/l2-voice'
import { useUi } from '@/store/ui'
import L2BrowserVoice from './l2-browser-voice'

const env = { online: true, llm: { enabled: false, voice: false } }
vi.mock('@/lib/useOnline', () => ({ useOnline: () => env.online }))
vi.mock('@/api/hooks', async (orig) => ({
  ...(await orig<typeof import('@/api/hooks')>()),
  useLlmStatus: () => ({ data: { ...env.llm, languages: [] } }),
}))

class FakeRecognition implements SpeechRecognitionLike {
  static last: FakeRecognition | null = null
  lang = ''
  interimResults = false
  continuous = false
  onresult: SpeechRecognitionLike['onresult'] = null
  onerror: SpeechRecognitionLike['onerror'] = null
  onend: SpeechRecognitionLike['onend'] = null
  started = false
  constructor() {
    FakeRecognition.last = this
  }
  start() {
    this.started = true
  }
  stop() {
    this.started = false
    this.onend?.()
  }
  abort() {
    this.stop()
  }
  /** Fire one result event: `[text, isFinal]` per result from resultIndex 0. */
  say(...results: [string, boolean][]) {
    const list = results.map(([transcript, isFinal]) => ({ isFinal, 0: { transcript }, length: 1 }))
    this.onresult?.({ resultIndex: 0, results: list })
  }
}

/** The console's complaint box: a react-controlled textarea, like react-hook-form's registered field. */
function Form() {
  const [value, setValue] = useState('fever since 2 days')
  return (
    <>
      <textarea id="chief_complaint" aria-label="complaint" value={value} onChange={(e) => setValue(e.target.value)} />
      <output data-testid="state">{value}</output>
      <L2BrowserVoice />
    </>
  )
}

const w = window as unknown as { webkitSpeechRecognition?: unknown; MediaRecorder?: unknown }

describe('intake l2-browser-voice', () => {
  beforeEach(() => {
    w.webkitSpeechRecognition = FakeRecognition
    env.online = true
    env.llm = { enabled: false, voice: false }
    useUi.setState({ lang: 'en' })
  })
  afterEach(() => {
    delete w.webkitSpeechRecognition
    delete w.MediaRecorder
    FakeRecognition.last = null
  })

  it('dictates in the UI language, shows interim text greyed and appends final text to the complaint', () => {
    useUi.setState({ lang: 'te' })
    render(<Form />)
    const button = screen.getByRole('button', { name: 'మాట్లాడి రాయండి (బ్రౌజర్)' })
    expect(button).toHaveAttribute('title', expect.stringContaining('te-IN'))
    fireEvent.click(button)
    const rec = FakeRecognition.last!
    expect(rec.started).toBe(true)
    expect(rec.lang).toBe('te-IN')
    expect(rec.interimResults).toBe(true)

    act(() => rec.say(['chest', false]))
    expect(screen.getByTestId('l2-voice-interim')).toHaveTextContent('chest')
    expect(screen.getByTestId('l2-voice-interim')).toHaveClass('italic')
    expect(screen.getByTestId('state')).toHaveTextContent('fever since 2 days')

    act(() => rec.say(['chest pain since morning', true]))
    expect(screen.getByTestId('state')).toHaveTextContent('fever since 2 days, chest pain since morning')
    expect(screen.getByRole('textbox', { name: 'complaint' })).toHaveValue('fever since 2 days, chest pain since morning')

    fireEvent.click(screen.getByRole('button', { name: 'మాట్లాడటం ఆపండి' }))
    expect(rec.started).toBe(false)
    expect(screen.queryByTestId('l2-voice-interim')).toBeNull()
  })

  it('uses en-IN and hi-IN for English and Hindi and warns about the online speech service', () => {
    const { unmount } = render(<Form />)
    const button = screen.getByRole('button', { name: 'Dictate (browser)' })
    expect(button).toHaveAttribute('title', expect.stringContaining("Chrome sends the audio to its online speech service"))
    fireEvent.click(button)
    expect(FakeRecognition.last!.lang).toBe('en-IN')
    unmount()
    useUi.setState({ lang: 'hi' })
    render(<Form />)
    fireEvent.click(screen.getByRole('button', { name: 'बोलकर लिखें (ब्राउज़र)' }))
    expect(FakeRecognition.last!.lang).toBe('hi-IN')
  })

  it('stops by itself after max_seconds', () => {
    vi.useFakeTimers()
    try {
      render(<Form />)
      fireEvent.click(screen.getByRole('button', { name: 'Dictate (browser)' }))
      const rec = FakeRecognition.last!
      act(() => vi.advanceTimersByTime(44_000))
      expect(rec.started).toBe(true)
      act(() => vi.advanceTimersByTime(1_500))
      expect(rec.started).toBe(false)
    } finally {
      vi.useRealTimers()
    }
  })

  it('is hidden when offline', () => {
    env.online = false
    const { container } = render(<L2BrowserVoice />)
    expect(container).toBeEmptyDOMElement()
  })

  it('is hidden when the Whisper button shows', () => {
    env.llm = { enabled: true, voice: true }
    w.MediaRecorder = class {}
    Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia: vi.fn() }, configurable: true })
    try {
      const { container } = render(<L2BrowserVoice />)
      expect(container).toBeEmptyDOMElement()
    } finally {
      Object.defineProperty(navigator, 'mediaDevices', { value: undefined, configurable: true })
    }
  })

  it('shows when the LLM layer is on but the browser cannot record for Whisper', () => {
    env.llm = { enabled: true, voice: true }
    render(<L2BrowserVoice />)
    expect(screen.getByRole('button', { name: 'Dictate (browser)' })).toBeInTheDocument()
  })

  it('is hidden when the browser has no SpeechRecognition', () => {
    delete w.webkitSpeechRecognition
    const { container } = render(<L2BrowserVoice />)
    expect(container).toBeEmptyDOMElement()
  })
})
