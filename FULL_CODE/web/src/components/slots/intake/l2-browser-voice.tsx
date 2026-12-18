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
import { useEffect } from 'react'
import { toast } from 'sonner'
import { appendToComplaint, MAX_SECONDS, SPEECH_LANG, speechCtor, useDictation, whisperShown } from '@/api/features/l2-voice'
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
  const { listening, interim, start, stop } = useDictation(
    lang,
    (text) => void appendToComplaint(text),
    (kind) => toast.error(t(`f.voice.${kind}`)),
  )

  const hidden = !speechCtor() || !online || whisperShown(!!(status.data?.enabled && status.data.voice))
  useEffect(() => {
    if (hidden) stop()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- stop only when the button goes away
  }, [hidden])
  if (hidden) return null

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
