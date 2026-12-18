/** F12 (L2): Web Speech API helpers for the browser dictation slot (`slots/intake/l2-browser-voice.tsx`). */
import { useEffect, useRef, useState } from 'react'
import type { Lang } from '@/store/ui'

/** config/features/voice.yaml max_seconds (GET /api/config does not expose feature configs). */
export const MAX_SECONDS = 45
export const SPEECH_LANG: Record<Lang, string> = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN' }

interface SpeechAlternative { transcript: string }
interface SpeechResult { isFinal: boolean; 0: SpeechAlternative; length: number }
interface SpeechEvent { resultIndex: number; results: ArrayLike<SpeechResult> }
interface SpeechErrorEvent { error: string }
export interface SpeechRecognitionLike {
  lang: string
  interimResults: boolean
  continuous: boolean
  onresult: ((e: SpeechEvent) => void) | null
  onerror: ((e: SpeechErrorEvent) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}
type SpeechCtor = new () => SpeechRecognitionLike

export function speechCtor(): SpeechCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as { SpeechRecognition?: SpeechCtor; webkitSpeechRecognition?: SpeechCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export function whisperShown(enabled: boolean): boolean {
  return enabled && typeof window !== 'undefined' && 'MediaRecorder' in window && !!navigator.mediaDevices?.getUserMedia
}

/** Append to the form's complaint box so react-hook-form sees an ordinary edit (the form is L1's). */
export function appendToComplaint(text: string): boolean {
  const box = document.getElementById('chief_complaint')
  const words = text.trim()
  if (!(box instanceof HTMLTextAreaElement) || !words) return false
  const current = box.value.trimEnd()
  const setValue = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')?.set
  setValue?.call(box, current ? `${current}, ${words}` : words)
  box.dispatchEvent(new Event('input', { bubbles: true }))
  return true
}

export type DictationError = 'denied' | 'network' | 'failed'

export interface Dictation {
  listening: boolean
  /** Words not final yet (shown greyed). */
  interim: string
  start: () => void
  stop: () => void
}

/**
 * Browser dictation (Web Speech API) in `lang`, stopping after `maxSeconds`. Each final phrase goes to
 * `onFinal`; errors other than silence go to `onError`. The caller checks `speechCtor()` before showing it.
 */
export function useDictation(lang: Lang, onFinal: (text: string) => void, onError: (kind: DictationError) => void, maxSeconds = MAX_SECONDS): Dictation {
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const rec = useRef<SpeechRecognitionLike | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const handlers = useRef({ onFinal, onError })
  useEffect(() => {
    handlers.current = { onFinal, onError }
  })
  useEffect(() => () => {
    window.clearTimeout(timer.current)
    rec.current?.abort()
  }, [])

  const stop = () => {
    window.clearTimeout(timer.current)
    rec.current?.stop()
  }

  const start = () => {
    const Ctor = speechCtor()
    if (!Ctor) return
    const r = new Ctor()
    r.lang = SPEECH_LANG[lang]
    r.interimResults = true
    r.continuous = true
    r.onresult = (e) => {
      let pending = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        if (!res) continue
        if (res.isFinal) handlers.current.onFinal(res[0].transcript)
        else pending += res[0].transcript
      }
      setInterim(pending)
    }
    r.onerror = (e) => {
      if (e.error === 'aborted' || e.error === 'no-speech') return
      handlers.current.onError(e.error === 'not-allowed' ? 'denied' : e.error === 'network' ? 'network' : 'failed')
    }
    r.onend = () => {
      window.clearTimeout(timer.current)
      setListening(false)
      setInterim('')
      rec.current = null
    }
    try {
      r.start()
    } catch {
      handlers.current.onError('failed')
      return
    }
    rec.current = r
    setListening(true)
    timer.current = window.setTimeout(stop, maxSeconds * 1000)
  }

  return { listening, interim, start, stop }
}
