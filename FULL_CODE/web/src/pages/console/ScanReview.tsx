/**
 * Review of a paper-form scan before it fills the intake form: the straightened page, every field with a
 * confidence pill, the ticked items, each handwriting box as a photo with a textbox, and the warnings.
 * Nothing here submits or triages: "Fill intake form" only pre-fills the form for the nurse.
 */
import { AlertTriangle, RotateCcw, Wand2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormScan, VitalName } from '@/api/types'
import { Button } from '@/components/ui/button'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'
import { VITAL_LABELS } from '@/lib/vitals'
import type { IntakeInput } from './schema'
import { BOXES, confidenceOf, initialHandwriting, scanToForm, type Box, type Confidence, type Handwriting } from './scanDraft'

const FIELD_LABELS: [string, MessageKey][] = [
  ['weight_kg', 'scan.weight'],
  ['age_years', 'form.age'],
  ['age_months', 'form.ageMonths'],
  ['sex', 'form.sex'],
  ['pregnant', 'form.pregnant'],
  ['arrival_mode', 'form.arrival'],
  ['days', 'scan.days'],
  ['chief_complaint', 'form.complaint'],
  ['known_conditions', 'form.conditions'],
  ['current_medications', 'form.medicines'],
]
const VITALS: VitalName[] = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct']
const BOX_LABELS: Record<Box, MessageKey> = { describe: 'scan.box.describe', medicines: 'scan.box.medicines' }
const SHOWN: Record<string, string> = { M: 'Male', F: 'Female', Y: 'Yes', N: 'No', unknown: 'Unsure', 'walk-in': 'Walk-in', 'brought by family': 'Family', 'ambulance-referred': 'Ambulance' }

function Pill({ level }: { level: Confidence }) {
  const t = useT()
  if (level === 'ok') return null
  const cls = { check: 'bg-abstain/15 text-abstain', notRead: 'bg-l1/15 text-l1', blank: 'border hairline text-muted' }[level]
  const label = { check: t('scan.check'), notRead: t('scan.notRead'), blank: t('scan.blank') }[level]
  return <span className={cn('shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium', cls)} data-confidence={level}>{label}</span>
}

interface Props {
  scan: FormScan
  onFill: (values: IntakeInput, check: string[]) => void
  onRetake: () => void
}

export function ScanReview({ scan, onFill, onRetake }: Props) {
  const t = useT()
  const [text, setText] = useState<Handwriting>(() => initialHandwriting(scan))
  const firstEmpty = useRef<HTMLTextAreaElement>(null)
  const boxes = BOXES.filter((b) => scan.crops[b])
  const focusBox = boxes.find((b) => !text[b])

  // Focus the first empty handwriting box so staff can type what they read (once, when the review opens).
  useEffect(() => firstEmpty.current?.focus(), [])

  const draft = scan.draft as unknown as Record<string, string>
  const rows = [
    // Staff vitals first (measured before the patient fills the rest), then weight and the patient's fields.
    ...VITALS.map((v) => ({ key: v, label: `${VITAL_LABELS[v].label} (${VITAL_LABELS[v].unit})` })),
    ...FIELD_LABELS.map(([key, label]) => ({ key, label: t(label) })),
  ]
    .map((r) => ({ ...r, guess: scan.fields[r.key], value: scan.fields[r.key]?.value ?? draft[r.key] ?? '' }))
    .filter((r) => r.guess || r.value)
  const ticked = Object.entries(scan.ticked).flatMap(([group, keys]) => keys.map((k) => ({ group, k })))

  return (
    <div className="space-y-5">
      {!scan.template_found && Object.values(scan.fields).some((g) => g.source === 'gemini') && <p className="rounded-lg border border-abstain/40 bg-abstain/10 px-3 py-2 text-sm text-abstain">{t('scan.noTemplate')}</p>}
      <div className={cn('grid gap-5', scan.page_preview && 'md:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]')}>
        {scan.page_preview && (
          <figure className="md:sticky md:top-0 md:self-start">
            <img src={scan.page_preview} alt={t('scan.preview')} className="w-full rounded-lg border hairline bg-white" />
            <figcaption className="mt-1 text-xs text-muted">{t('scan.preview')}</figcaption>
          </figure>
        )}
        <div className="min-w-0 space-y-5">
          <section aria-label={t('scan.fields')}>
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t('scan.fields')}</h3>
            <dl className="rounded-lg border hairline">
              {rows.map((r) => (
                <div key={r.key} className="flex items-center gap-3 border-t hairline px-3 py-2 text-sm first:border-t-0" data-field={r.key}>
                  <dt className="w-40 shrink-0 text-muted">{r.label}</dt>
                  <dd className="min-w-0 flex-1">
                    <span className="break-words">{r.value ? (SHOWN[r.value] ?? r.value) : '—'}</span>
                    {r.guess?.note && r.guess.note !== 'not marked' && <span className="block text-xs text-muted">{r.guess.note}</span>}
                    {r.key === 'weight_kg' && r.value && <span className="block text-xs text-muted">{t('scan.weightNote')}</span>}
                  </dd>
                  <Pill level={confidenceOf(r.guess)} />
                </div>
              ))}
            </dl>
          </section>

          {ticked.length > 0 && (
            <section aria-label={t('scan.ticked')}>
              <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t('scan.ticked')}</h3>
              <ul className="flex flex-wrap gap-1.5">
                {ticked.map(({ group, k }) => (
                  <li key={`${group}.${k}`} className="rounded-full border hairline bg-raised px-2.5 py-1 text-xs">{k.replaceAll('_', ' ')}</li>
                ))}
              </ul>
            </section>
          )}

          {boxes.length > 0 && (
            <section aria-label={t('scan.handwriting')} className="space-y-3">
              <h3 className="text-xs font-medium uppercase tracking-wider text-muted">{t('scan.handwriting')}</h3>
              {boxes.map((b) => (
                <div key={b}>
                  <label htmlFor={`hw-${b}`} className="mb-1 block text-xs font-medium text-muted">{t(BOX_LABELS[b])}</label>
                  <img src={scan.crops[b]} alt={t(BOX_LABELS[b])} className="mb-1.5 max-h-40 w-full rounded-md border hairline bg-white object-contain" />
                  <textarea
                    id={`hw-${b}`}
                    ref={b === focusBox ? firstEmpty : undefined}
                    rows={2}
                    value={text[b]}
                    onChange={(e) => setText((s) => ({ ...s, [b]: e.target.value }))}
                    placeholder={t('scan.typeHere')}
                    className="w-full rounded-lg border hairline bg-surface px-3 py-2 text-[15px] placeholder:text-sm placeholder:text-muted/60 focus:border-accent focus:outline-none"
                  />
                </div>
              ))}
            </section>
          )}

          {scan.warnings.length > 0 && (
            <section aria-label={t('scan.warnings')} className="rounded-lg border border-abstain/40 bg-abstain/10 p-3">
              <h3 className="mb-1 flex items-center gap-1.5 text-sm font-medium text-abstain">
                <AlertTriangle aria-hidden className="size-4" /> {t('scan.warnings')}
              </h3>
              <ul className="list-disc space-y-0.5 pl-5 text-sm">
                {scan.warnings.map((w) => <li key={w}>{w}</li>)}
              </ul>
            </section>
          )}
        </div>
      </div>

      <div className="flex flex-wrap justify-end gap-2 border-t hairline pt-4">
        <Button variant="ghost" onClick={onRetake}>
          <RotateCcw aria-hidden className="size-4" /> {t('scan.retake')}
        </Button>
        <Button variant="primary" onClick={() => { const r = scanToForm(scan, text); onFill(r.values, r.check) }}>
          <Wand2 aria-hidden className="size-4" /> {t('scan.fill')}
        </Button>
      </div>
    </div>
  )
}
