import { zodResolver } from '@hookform/resolvers/zod'
import { Eraser, Loader2, Send } from 'lucide-react'
import { useEffect, useImperativeHandle, useState, type Ref } from 'react'
import { useForm, useWatch, type UseFormReturn } from 'react-hook-form'
import type { TriageRequest, VitalName } from '@/api/types'
import { Button } from '@/components/ui/button'
import { VitalChip } from '@/components/VitalChip'
import { cn } from '@/lib/cn'
import { useT } from '@/i18n'
import { cleanVitals, VITAL_LABELS } from '@/lib/vitals'
import { VoiceButton } from './VoiceButton'
import { ARRIVAL_MODES, EMPTY_FORM, intakeSchema, showsPregnancy, type IntakeInput } from './schema'

export interface LoadOptions {
  /** Fields to ring amber for the nurse to check (e.g. read from a paper form with low confidence). Each ring clears when that field is edited. */
  check?: string[]
}

export interface IntakeFormHandle {
  load: (values: IntakeInput, options?: LoadOptions) => void
  clear: () => void
  focusVital: (name: VitalName) => void
}

interface Props {
  onSubmit: (req: TriageRequest) => void
  pending: boolean
  highlight?: VitalName[]
  ref?: Ref<IntakeFormHandle>
}

const QUICK_PICKS = ['chest pain', 'fever', 'breathing difficulty', 'vomiting', 'headache', 'injury', 'snake bite', 'eye redness']
// No example numbers in vital fields: a grey "98" reads like a recorded SpO2. Blank means not measured.
const VITALS: VitalName[] = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct']

const field = 'h-11 w-full rounded-lg border hairline bg-surface px-3 text-[15px] placeholder:text-muted/50 placeholder:text-sm placeholder:font-sans focus:border-accent focus:outline-none'
const labelCls = 'mb-1 block text-xs font-medium text-muted'
const ring = 'border-abstain ring-2 ring-abstain/60'

function Segmented<T extends string>({ form, name, options, labels, check = false }: { form: UseFormReturn<IntakeInput, unknown, TriageRequest>; name: 'sex' | 'arrival_mode' | 'pregnant'; options: readonly T[]; labels?: Record<string, string>; check?: boolean }) {
  const value = useWatch({ control: form.control, name })
  return (
    <div role="radiogroup" aria-label={name.replace('_', ' ')} data-check={check || undefined} className={cn('grid auto-cols-fr grid-flow-col gap-1 rounded-lg border hairline bg-surface p-1', check && ring)}>
      {options.map((o) => (
        <label
          key={o}
          className={cn(
            'grid min-h-10 cursor-pointer place-items-center rounded-md px-2 text-center text-sm transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-accent',
            value === o ? 'bg-accent text-bg font-medium' : 'text-muted hover:text-text',
          )}
        >
          <input type="radio" value={o} className="sr-only" {...form.register(name)} />
          {labels?.[o] ?? o}
        </label>
      ))}
    </div>
  )
}

export function IntakeForm({ onSubmit, pending, highlight = [], ref }: Props) {
  const form = useForm<IntakeInput, unknown, TriageRequest>({ resolver: zodResolver(intakeSchema), defaultValues: EMPTY_FORM, mode: 'onSubmit' })
  const { register, handleSubmit, formState, setValue, reset, setFocus, control } = form
  const [ageYears, sex, ...vitalValues] = useWatch({ control, name: ['age_years', 'sex', 'bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct'] })
  const age = /^\d+$/.test(ageYears) ? Number(ageYears) : NaN
  const showMonths = Number.isFinite(age) && age < 2
  const showPregnant = showsPregnancy(sex, age)

  const num = (v: string | undefined) => (v && v.trim() !== '' && Number.isFinite(Number(v)) ? Number(v) : null)
  const [bs, bd, p, tc, s] = vitalValues.map(num)
  const cleaned = cleanVitals({ bp_systolic: bs, bp_diastolic: bd, pulse_bpm: p, temp_c: tc, spo2_pct: s })

  // Amber "check this" rings from a paper-form scan; editing a field clears its ring.
  const [check, setCheck] = useState<ReadonlySet<string>>(() => new Set())
  const uncheck = (name: string) => setCheck((c) => (c.has(name) ? new Set([...c].filter((n) => n !== name)) : c))
  const checkCls = (name: string) => check.has(name) && ring
  const checkAttr = (name: string) => (check.has(name) ? { 'data-check': true } : {})

  const clearForm = () => {
    reset(EMPTY_FORM)
    setCheck(new Set())
    setFocus('age_years')
  }

  useImperativeHandle(ref, () => ({
    load: (values, options) => {
      reset(values)
      setCheck(new Set(options?.check ?? []))
    },
    clear: clearForm,
    focusVital: (name) => setFocus(name),
  }))

  useEffect(() => setFocus('age_years'), [setFocus])

  const t = useT()
  const complaint = useWatch({ control, name: 'chief_complaint' })
  const addPick = (p: string) => setValue('chief_complaint', complaint ? `${complaint}, ${p}` : p, { shouldDirty: true })
  const errors = Object.values(formState.errors).map((e) => e?.message).filter(Boolean) as string[]

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      onChange={(e) => { const el = e.target as EventTarget; if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) uncheck(el.name) }}
      noValidate
      aria-label="Intake form"
      className="space-y-5"
    >
      <fieldset className="grid grid-cols-[1fr_1fr] gap-3">
        <legend className="sr-only">Patient</legend>
        <div>
          <label htmlFor="age_years" className={labelCls}>{t('form.age')}</label>
          <input id="age_years" inputMode="numeric" autoComplete="off" className={cn(field, 'tabular', checkCls('age_years'))} {...checkAttr('age_years')} aria-invalid={!!formState.errors.age_years} {...register('age_years')} />
        </div>
        {/* One slot for months (under 2 y) or pregnancy (F 15–49): never both, and the form never changes height. */}
        <div className="min-h-[4.75rem]">
          {showPregnant ? (
            <>
              <span className={labelCls}>{t('form.pregnant')}</span>
              <Segmented form={form} name="pregnant" check={check.has('pregnant')} options={['Y', 'N', 'unknown'] as const} labels={{ Y: 'Yes', N: 'No', unknown: 'Unsure' }} />
            </>
          ) : (
            <div className={cn(!showMonths && 'invisible')} aria-hidden={!showMonths}>
              <label htmlFor="age_months" className={labelCls}>{t('form.ageMonths')}</label>
              <input id="age_months" inputMode="numeric" autoComplete="off" tabIndex={showMonths ? 0 : -1} className={cn(field, 'tabular', checkCls('age_months'))} {...checkAttr('age_months')} {...register('age_months')} />
            </div>
          )}
        </div>
        <div className="col-span-2">
          <span className={labelCls}>{t('form.sex')}</span>
          <Segmented form={form} name="sex" check={check.has('sex')} options={['M', 'F', 'Other'] as const} labels={{ M: 'Male', F: 'Female', Other: 'Other' }} />
        </div>
        <div className="col-span-2">
          <span className={labelCls}>{t('form.arrival')}</span>
          <Segmented form={form} name="arrival_mode" check={check.has('arrival_mode')} options={ARRIVAL_MODES} labels={{ 'walk-in': 'Walk-in', 'brought by family': 'Family', 'ambulance-referred': 'Ambulance' }} />
        </div>
      </fieldset>

      <fieldset>
        <legend className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t('form.vitals')}</legend>
        <div className="grid grid-cols-2 gap-x-3 gap-y-3 sm:grid-cols-[1fr_1fr]">
          {VITALS.map((name) => {
            const meta = VITAL_LABELS[name]
            const reading = cleaned.readings[name]
            const hot = highlight.includes(name)
            return (
              <div key={name} className={cn(name === 'spo2_pct' && 'col-span-2 sm:col-span-1')}>
                <label htmlFor={name} className={labelCls}>
                  {meta.label} <span className="font-normal">({meta.unit})</span>
                </label>
                <input
                  id={name}
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder={t('form.notMeasured')}
                  className={cn(field, 'tabular', (hot || check.has(name)) && ring)}
                  {...checkAttr(name)}
                  aria-describedby={`${name}-state`}
                  {...register(name)}
                />
                <div id={`${name}-state`} className="mt-1 h-5" aria-live="polite">
                  {vitalValues[VITALS.indexOf(name)]?.trim() ? <VitalChip reading={reading} /> : null}
                </div>
              </div>
            )
          })}
        </div>
        {cleaned.escalate_on_doubt.map((d) => (
          <p key={d} className="mt-1 text-xs text-abstain">{d}</p>
        ))}
      </fieldset>

      <div>
        <label htmlFor="chief_complaint" className={labelCls}>{t('form.complaint')}</label>
        <textarea
          id="chief_complaint"
          rows={3}
          placeholder="e.g. seene mein dard, pasina"
          className={cn(field, 'h-auto py-2 leading-relaxed', checkCls('chief_complaint'))}
          {...checkAttr('chief_complaint')}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              e.currentTarget.form?.requestSubmit()
            }
          }}
          {...register('chief_complaint')}
        />
        <div className="mt-2 flex flex-wrap gap-1.5" aria-label="Quick picks">
          <VoiceButton onText={(text) => setValue('chief_complaint', complaint ? `${complaint}, ${text}` : text, { shouldDirty: true })} />
          {QUICK_PICKS.map((p) => (
            <button key={p} type="button" tabIndex={-1} onClick={() => addPick(p)} className="rounded-full border hairline px-2.5 py-1 text-xs text-muted hover:border-accent hover:text-text">
              + {p}
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="known_conditions" className={labelCls}>{t('form.conditions')}</label>
          <input id="known_conditions" autoComplete="off" placeholder="e.g. sugar; BP" className={cn(field, checkCls('known_conditions'))} {...checkAttr('known_conditions')} {...register('known_conditions')} />
        </div>
        <div>
          <label htmlFor="current_medications" className={labelCls}>{t('form.medicines')}</label>
          <input id="current_medications" autoComplete="off" placeholder="e.g. metformin 500" className={cn(field, checkCls('current_medications'))} {...checkAttr('current_medications')} {...register('current_medications')} />
        </div>
      </div>

      {errors.length > 0 && (
        <ul role="alert" className="rounded-lg border border-l1/40 bg-l1/10 p-3 text-sm text-l1">
          {errors.map((e) => <li key={e}>{e}</li>)}
        </ul>
      )}

      <div className="flex items-center gap-2">
        <Button type="submit" variant="primary" size="lg" disabled={pending} className="flex-1">
          {pending ? <Loader2 aria-hidden className="size-4 animate-spin" /> : <Send aria-hidden className="size-4" />} {t('form.triage')}
          {pending && <span className="sr-only">{t('form.triaging')}</span>}
          <kbd className="tabular ml-1 rounded bg-bg/15 px-1.5 text-[11px]">Enter</kbd>
        </Button>
        <Button variant="ghost" size="lg" onClick={clearForm} aria-label="Clear form (Esc)">
          <Eraser aria-hidden className="size-4" /> <kbd className="tabular text-[11px]">Esc</kbd>
        </Button>
      </div>
    </form>
  )
}
