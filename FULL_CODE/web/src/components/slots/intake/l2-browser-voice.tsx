/**
 * F12 (L2): "Dictate (browser)" for the complaint box when the Whisper button is not shown.
 *
 * Uses the browser's Web Speech API (en-IN / hi-IN / te-IN from the UI language). Interim words show greyed
 * next to the button; each final phrase is appended to the complaint (`#chief_complaint`) for the nurse to
 * read and edit. Hidden when the Whisper button shows (LLM layer with voice on), when the device is offline,
 * or when the browser has no SpeechRecognition. Chrome sends the audio to its online speech service, so the
 * tooltip says to use synthetic speech only in the demo.
 */
import { Mic, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { appendToComplaint, MAX_SECONDS, SPEECH_LANG, speechCtor, whisperShown, type SpeechRecognitionLike } from '@/api/features/l2-voice'
import { useLlmStatus } from '@/api/hooks'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useOnline } from '@/lib/useOnline'
import { useUi } from '@/store/ui'

export const order = 10

export default function L2BrowserVoice() {
  const t = useT()
  const lang = useUi((s) => s.lang)
  const online = useOnline()
  const status = useLlmStatus()
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const rec = useRef<SpeechRecognitionLike | null>(null)
  const timer = useRef<number | undefined>(undefined)

  const Ctor = speechCtor()
  const hidden = !Ctor || !online || whisperShown(!!(status.data?.enabled && status.data.voice))

  useEffect(() => () => {
    window.clearTimeout(timer.current)
    rec.current?.abort()
  }, [])
  useEffect(() => {
    if (hidden) rec.current?.abort()
  }, [hidden])

  if (hidden) return null

  const stop = () => {
    window.clearTimeout(timer.current)
    rec.current?.stop()
  }

  const start = () => {
    const r = new Ctor()
    r.lang = SPEECH_LANG[lang]
    r.interimResults = true
    r.continuous = true
    r.onresult = (e) => {
      let pending = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        if (!res) continue
        if (res.isFinal) appendToComplaint(res[0].transcript)
        else pending += res[0].transcript
      }
      setInterim(pending)
    }
    r.onerror = (e) => {
      if (e.error === 'aborted' || e.error === 'no-speech') return
      toast.error(t(e.error === 'not-allowed' ? 'f.voice.denied' : e.error === 'network' ? 'f.voice.network' : 'f.voice.failed'))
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
      toast.error(t('f.voice.failed'))
      return
    }
    rec.current = r
    setListening(true)
    timer.current = window.setTimeout(stop, MAX_SECONDS * 1000)
  }

  const label = listening ? t('f.voice.stop') : t('f.voice.dictate')
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <button
        type="button"
        onClick={listening ? stop : start}
        aria-pressed={listening}
        aria-label={label}
        title={t('f.voice.tooltip', { lang: SPEECH_LANG[lang], max: MAX_SECONDS })}
        className={cn(
          'inline-flex items-center gap-1.5 rounded-full border hairline px-2.5 py-1 text-xs',
          listening ? 'border-l1 text-l1' : 'text-muted hover:border-accent hover:text-text',
        )}
      >
        {listening ? <Square aria-hidden className="size-3.5" /> : <Mic aria-hidden className="size-3.5" />}
        {label}
      </button>
      {listening && (
        <span data-testid="l2-voice-interim" aria-live="polite" className="truncate text-xs italic text-muted/70">
          {interim || t('f.voice.listening')}
        </span>
      )}
    </span>
  )
}
