/**
 * F48 "Read prescription": a photo of a prescription → the medicines as a draft in Current medicines, ringed
 * for the nurse to check. Hidden when the LLM vision layer is off (same status as the paper-form scan).
 * Only synthetic or blank prescriptions in demos. Owner: L1 (01-LAPTOP-1-SPEC.md F48).
 */
import { FileImage, Loader2 } from 'lucide-react'
import { useRef } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { useReadPrescription } from '@/api/features/l1-meds'
import { useScanStatus } from '@/api/hooks'
import { useT } from '@/i18n'
import { shrinkImage } from '@/lib/shrinkImage'

export function PrescriptionButton({ onDraft }: { onDraft: (text: string) => void }) {
  const t = useT()
  const status = useScanStatus()
  const read = useReadPrescription()
  const input = useRef<HTMLInputElement>(null)
  if (!status.data?.any_form) return null

  const pick = async (file: File | undefined) => {
    if (!file) return
    const image = await shrinkImage(file).catch(() => file)
    read.mutate(image, {
      onSuccess: (d) => {
        if (d.unreadable || !d.current_medications) return void toast.error(t('f.meds.rxUnreadable'))
        onDraft(d.current_medications)
        toast.message(t('f.meds.rxFilled', { n: d.lines.length }))
      },
      onError: (e) => toast.error(e instanceof ApiError && e.status !== 500 ? `${t('f.meds.rxFailed')}: ${String(e.detail)}` : t('f.meds.rxFailed')),
    })
  }

  return (
    <>
      <button type="button" onClick={() => input.current?.click()} disabled={read.isPending} title={t('f.meds.rxHint')} className="inline-flex items-center gap-1 text-[11px] font-medium text-accent hover:underline disabled:opacity-60">
        {read.isPending ? <Loader2 aria-hidden className="size-3 animate-spin" /> : <FileImage aria-hidden className="size-3" />} {t('f.meds.rx')}
      </button>
      <input ref={input} type="file" accept="image/*" capture="environment" hidden aria-label={t('f.meds.rx')} onChange={(e) => { void pick(e.target.files?.[0]); e.target.value = '' }} />
    </>
  )
}
