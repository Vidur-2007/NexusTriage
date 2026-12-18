/**
 * "Scan paper form": photograph a filled paper intake form (phone/tablet camera, or a file on a laptop),
 * read it on the server (offline; Gemini only when the LLM layer is on), review, then pre-fill the intake
 * form. The photo is shrunk in the browser first. Nothing is triaged or submitted from here.
 */
import { ImageUp, Loader2, Printer, ScanLine } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'
import { ApiError, apiUrl, USE_MOCKS } from '@/api/client'
import { useScanForm, useScanStatus } from '@/api/hooks'
import type { FormScan } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogTrigger } from '@/components/ui/dialog'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { shrinkImage } from '@/lib/shrinkImage'
import { ScanReview } from './ScanReview'
import type { IntakeInput } from './schema'

// With mocks on there is no backend to render the form, so link the PDF built from it (docs/intake-form.pdf).
const BLANK_FORM = USE_MOCKS ? '/intake-form.pdf' : apiUrl('/intake-form')

export function ScanFormButton({ onFill }: { onFill: (values: IntakeInput, check: string[]) => void }) {
  const t = useT()
  const status = useScanStatus()
  const scanForm = useScanForm()
  const [open, setOpen] = useState(false)
  const [scan, setScan] = useState<FormScan | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  // After "Fill", the console moves focus into the form: don't let the dialog pull it back to its trigger.
  const filled = useRef(false)

  const reset = () => {
    setScan(null)
    setError(null)
    scanForm.reset()
    if (input.current) input.current.value = ''
  }

  const read = async (file: File | undefined) => {
    if (!file) return
    setError(null)
    const photo = await shrinkImage(file)
    scanForm.mutate(photo, {
      onSuccess: (result) => {
        // Nothing read (no corner markers and Gemini off or failed): stay here and say why, no empty review.
        if (!result.template_found && Object.keys(result.fields).length === 0) {
          setError(result.warnings[0] ?? t('scan.noMarkers'))
          if (input.current) input.current.value = ''
          return
        }
        setScan(result)
      },
      onError: (e) => setError(e instanceof ApiError && e.status !== 500 ? `${t('scan.failed')}: ${String(e.detail)}` : t('scan.failed')),
    })
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    void read(e.dataTransfer.files[0])
  }

  const s = status.data
  const gemini = !!(s?.handwriting || s?.any_form)
  const plan = s ? [t('scan.offline'), s.handwriting ? t('scan.hwGemini') : t('scan.hwPhoto'), ...(s.any_form ? [t('scan.anyForm')] : [])].join(' · ') : t('scan.offline')

  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (!o) reset() }}>
      <DialogTrigger asChild>
        <Button variant="secondary" size="sm">
          <ScanLine aria-hidden className="size-4" /> {t('scan.button')}
        </Button>
      </DialogTrigger>
      <DialogContent
        title={scan ? t('scan.review') : t('scan.title')}
        description={scan ? undefined : t('scan.description')}
        className={cn(scan && 'max-h-[92dvh] w-[min(96vw,60rem)] overflow-y-auto')}
        onCloseAutoFocus={(e) => {
          if (filled.current) e.preventDefault()
          filled.current = false
        }}
      >
        {scan ? (
          <ScanReview
            scan={scan}
            onRetake={reset}
            onFill={(values, check) => {
              filled.current = true
              setOpen(false)
              reset()
              onFill(values, check)
            }}
          />
        ) : (
          <div className="space-y-4">
            <label
              onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              className={cn(
                'flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed hairline px-4 py-8 text-center transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-accent',
                dragging ? 'border-accent bg-accent/5' : 'hover:border-accent',
              )}
            >
              {scanForm.isPending ? <Loader2 aria-hidden className="size-7 animate-spin text-accent" /> : <ImageUp aria-hidden className="size-7 text-muted" />}
              <span className="font-medium">{scanForm.isPending ? t('scan.reading') : t('scan.pick')}</span>
              {!scanForm.isPending && <span className="text-xs text-muted">{t('scan.drop')}</span>}
              <input
                ref={input}
                type="file"
                accept="image/*"
                capture="environment"
                className="sr-only"
                disabled={scanForm.isPending}
                aria-label={t('scan.pick')}
                onChange={(e) => void read(e.target.files?.[0])}
              />
            </label>
            {error && <p role="alert" className="rounded-lg border border-l1/40 bg-l1/10 px-3 py-2 text-sm text-l1">{error}</p>}
            <p className="text-sm text-muted" data-testid="scan-plan">{plan}</p>
            {gemini && <p className="text-xs text-abstain">{t('scan.geminiNote')}</p>}
            <a href={BLANK_FORM} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm text-accent hover:underline">
              <Printer aria-hidden className="size-4" /> {t('scan.print')}
            </a>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
