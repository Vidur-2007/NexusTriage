/** F12 (L2): Web Speech API helpers for the browser dictation slot (`slots/intake/l2-browser-voice.tsx`). */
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
