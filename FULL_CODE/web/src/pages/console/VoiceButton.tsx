/**
 * Mic button for the complaint box (Part D spec, Console: "a mic button (Wave 3, LLM layer) hidden when
 * unavailable"). Records with MediaRecorder, sends the audio to POST /api/llm/transcribe (Whisper) and
 * appends the text for the nurse to read and edit before triage. Hidden when the LLM layer or the
 * browser's recorder is unavailable.
 */
import { Loader2, Mic, Square } from 'lucide-react'
import { useRef, useState } from 'react'
import { toast } from 'sonner'
import { useLlmStatus, useTranscribe } from '@/api/hooks'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

const MAX_SECONDS = 45

export function VoiceButton({ onText }: { onText: (text: string) => void }) {
  const t = useT()
  const status = useLlmStatus()
  const transcribe = useTranscribe()
  const [recording, setRecording] = useState(false)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | undefined>(undefined)

  const supported = typeof window !== 'undefined' && 'MediaRecorder' in window && !!navigator.mediaDevices?.getUserMedia
  if (!supported || !status.data?.enabled || !status.data.voice) return null

  const stop = () => {
    window.clearTimeout(timer.current)
    recorder.current?.stop()
  }

  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const rec = new MediaRecorder(stream)
      const chunks: Blob[] = []
      rec.ondataavailable = (e) => chunks.push(e.data)
      rec.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop())
        setRecording(false)
        transcribe.mutate(new Blob(chunks, { type: rec.mimeType || 'audio/webm' }), {
          onSuccess: (res) => onText(res.text),
          onError: () => toast.error(t('llm.voiceFailed')),
        })
      }
      recorder.current = rec
      rec.start()
      setRecording(true)
      timer.current = window.setTimeout(stop, MAX_SECONDS * 1000)
    } catch {
      toast.error(t('llm.voiceFailed'))
    }
  }

  const busy = transcribe.isPending
  return (
    <button
      type="button"
      onClick={recording ? stop : () => void start()}
      disabled={busy}
      aria-pressed={recording}
      aria-label={recording ? t('llm.stop') : busy ? t('llm.transcribing') : t('llm.record')}
      title={recording ? t('llm.stop') : t('llm.record')}
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border hairline px-2.5 py-1 text-xs',
        recording ? 'border-l1 text-l1' : 'text-muted hover:border-accent hover:text-text',
      )}
    >
      {busy ? <Loader2 aria-hidden className="size-3.5 animate-spin" /> : recording ? <Square aria-hidden className="size-3.5" /> : <Mic aria-hidden className="size-3.5" />}
      {recording ? t('llm.stop') : busy ? t('llm.transcribing') : t('llm.record')}
    </button>
  )
}
