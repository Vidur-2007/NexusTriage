import { zodResolver } from '@hookform/resolvers/zod'
import { Eraser, Loader2, Send } from 'lucide-react'
import { useEffect, useImperativeHandle, useState, type Ref } from 'react'
import { useForm, useWatch, type UseFormReturn } from 'react-hook-form'
import type { TriageRequest, VitalName } from '@/api/types'
import { Button } from '@/components/ui/button'
import { IntakeSlots } from '@/components/slots/IntakeSlots'
import { VitalChip } from '@/components/VitalChip'
import { cn } from '@/lib/cn'
import type { MessageKey } from '@/i18n'
import { useLabels } from '@/i18n/labels'
import { useUi } from '@/store/ui'
import { cleanVitals, VITAL_LABELS } from '@/lib/vitals'
import { hasRule, useVitalBands, type BandVital } from '@/api/features/l1-risk'
import { clearSaved, loadSaved, saveForm, type Saved } from '@/lib/offline/autosave'
import { PrescriptionButton } from './PrescriptionButton'
import { PregnancyPrompts } from './PregnancyPrompts'
import { VoiceButton } from './VoiceButton'
import { ZoneBar } from './ZoneBar'
import { ARRIVAL_MODES, EMPTY_FORM, intakeSchema, showsPregnancy, type IntakeInput } from './schema'

export interface LoadOptions {
  /** Fields to ring amber for the nurse to check (e.g. read from a paper form with low confidence). Each ring clears when that field is edited. */
  check?: string[]
}

export interface IntakeFormHandle {
  load: (values: IntakeInput, options?: LoadOptions) => void
  clear: () => void
  focusVital: (name: VitalName) => void
  /** F46: the optional allergy field. Not part of the request: stored apart after triage, never sent to the models. */
  getAllergies: () => string
}

interface Props {
  onSubmit: (req: TriageRequest) => void
  pending: boolean
  highlight?: VitalName[]
  ref?: Ref<IntakeFormHandle>
}

// Each pick is shown in the screen's language. Hindi picks insert the Hindi phrase (triage reads Devanagari
// the same as English: same flags, same category); Telugu script isn't read by triage yet, so Telugu picks
// insert the English phrase.
const QUICK_PICKS = ['chest pain', 'fever', 'breathing difficulty', 'vomiting', 'headache', 'injury', 'snake bite', 'eye redness']
// No example numbers in vital fields: a grey "98" reads like a recorded SpO2. Blank means not measured.
const VITALS: VitalName[] = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct']

const field = 'h-11 w-full rounded-lg border hairline bg-surface px-3 text-[15px] placeholder:text-muted/50 placeholder:text-sm placeholder:font-sans focus:border-accent focus:outline-none'
const labelCls = 'mb-1 block text-xs font-medium text-muted'
const ring = 'border-abstain ring-2 ring-abstain/60'

function Segmented<T extends string>({ form, name, options, check = false }: { form: UseFormReturn<IntakeInput, unknown, TriageRequest>; name: 'sex' | 'arrival_mode' | 'pregnant'; options: readonly T[]; check?: boolean }) {
  const value = useWatch({ control: form.control, name })
  const { option } = useLabels()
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
          {option(o)}
        </label>
      ))}
    </div>
  )
}

export function IntakeForm({ onSubmit, pending, highlight = [], ref }: Props) {
  const form = useForm<IntakeInput, unknown, TriageRequest>({ resolver: zodResolver(intakeSchema), defaultValues: EMPTY_FORM, mode: 'onSubmit' })
  const { register, handleSubmit, formState, setValue, reset, setFocus, control, getValues } = form
  const [ageYears, sex, ...vitalValues] = useWatch({ control, name: ['age_years', 'sex', 'bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct'] })
  const age = /^\d+$/.test(ageYears) ? Number(ageYears) : NaN
  const showMonths = Number.isFinite(age) && age < 2
  const showPregnant = showsPregnancy(sex, age)
  // F27 paediatric mode: under 12, age-specific ranges beside the vitals and "Parent's words"; under 5, BP
  // only when measured. Pure UI: the pipeline gets exactly the same fields.
  const [ageMonthsText, pregnantValue] = useWatch({ control, name: ['age_months', 'pregnant'] })
  const months = showMonths && /^\d+$/.test(ageMonthsText ?? '') ? Number(ageMonthsText) : null
  const paeds = Number.isFinite(age) && age < 12
  const under5 = Number.isFinite(age) && age < 5
  const pregnantY = showPregnant && pregnantValue === 'Y'
  const bands = useVitalBands(Number.isFinite(age) ? age : null, months, pregnantY).data
  const [bpShown, setBpShown] = useState(false)

  const num = (v: string | undefined) => (v && v.trim() !== '' && Number.isFinite(Number(v)) ? Number(v) : null)
  const [bs, bd, p, tc, s] = vitalValues.map(num)
  const bpVisible = !under5 || bpShown || bs != null || bd != null
  const cleaned = cleanVitals({ bp_systolic: bs, bp_diastolic: bd, pulse_bpm: p, temp_c: tc, spo2_pct: s })

  // Amber "check this" rings from a paper-form scan; editing a field clears its ring.
  const [check, setCheck] = useState<ReadonlySet<string>>(() => new Set())
  const uncheck = (name: string) => setCheck((c) => (c.has(name) ? new Set([...c].filter((n) => n !== name)) : c))
  const checkCls = (name: string) => check.has(name) && ring
  const checkAttr = (name: string) => (check.has(name) ? { 'data-check': true } : {})

  const [allergies, setAllergies] = useState('')

  const clearForm = () => {
    setAllergies('')
    reset(EMPTY_FORM)
    setCheck(new Set())
    setBpShown(false)
    setFocus('age_years')
  }

  const load = (values: IntakeInput, options?: LoadOptions) => {
    setAllergies('')
    reset(values)
    setCheck(new Set(options?.check ?? []))
    setBpShown(false)
  }
  /** The form as a request, or null while it is not valid yet (feature slots read it; nothing is submitted). */
  const currentRequest = (): TriageRequest | null => {
    const parsed = intakeSchema.safeParse(getValues())
    return parsed.success ? parsed.data : null
  }

  useImperativeHandle(ref, () => ({
    load,
    clear: clearForm,
    focusVital: (name) => setFocus(name),
    getAllergies: () => allergies.trim(),
  }))

  /** F48: the medicines read from a prescription photo, as a draft the nurse checks (ringed). */
  const fillMedicines = (text: string) => {
    const now = getValues('current_medications')?.trim()
    setValue('current_medications', now ? `${now}; ${text}` : text, { shouldDirty: true })
    setCheck((c) => new Set([...c, 'current_medications']))
  }

  useEffect(() => setFocus('age_years'), [setFocus])

  // F29 autosave: every change goes to localStorage; on load, offer to restore (not when the URL loads a
  // stored visit or a pre-alert). Nothing is saved until the offer is answered.
  const [saved, setSaved] = useState<Saved | null>(() => (/[?&](load|prealert)=/.test(window.location.search) ? null : loadSaved()))
  const allValues = useWatch({ control })
  useEffect(() => {
    if (saved) return
    const timer = setTimeout(() => saveForm(allValues as IntakeInput), 250)
    return () => clearTimeout(timer)
  }, [allValues, saved])
  const restore = () => {
    if (saved) load(saved.values)
    setSaved(null)
  }
  const discard = () => {
    clearSaved()
    setSaved(null)
  }

  const { t, vital } = useLabels()
  const lang = useUi((s) => s.lang)
  const complaint = useWatch({ control, name: 'chief_complaint' })
  const addPick = (p: string) => setValue('chief_complaint', complaint ? `${complaint}, ${p}` : p, { shouldDirty: true })
  // Schema messages are i18n keys; a number error names its vital.
  const errors = Object.entries(formState.errors).flatMap(([name, e]) => {
    const msg = e?.message
    if (!msg) return []
    return [msg === 'err.number' ? t('err.number', { label: vital(name as VitalName) }) : t(msg as MessageKey)]
  })

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      onChange={(e) => { const el = e.target as EventTarget; if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) uncheck(el.name) }}
      noValidate
      aria-label="Intake form"
      className="space-y-5"
    >
      {saved && (
        <div role="alert" data-restore className="flex flex-wrap items-center gap-2 rounded-lg border border-accent/50 bg-accent/10 px-3 py-2 text-sm">
          <span className="mr-auto">{t('f.offline.restore', { time: new Date(saved.saved_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) })}</span>
          <Button size="sm" variant="primary" onClick={restore}>{t('f.offline.restoreYes')}</Button>
          <Button size="sm" variant="ghost" onClick={discard}>{t('f.offline.restoreNo')}</Button>
        </div>
      )}
      <fieldset className="grid grid-cols-[1fr_1fr] gap-3">
        <legend className="sr-only">{t('form.patient')}</legend>
        <div>
          <label htmlFor="age_years" className={labelCls}>{t('form.age')}</label>
          <input id="age_years" inputMode="numeric" autoComplete="off" className={cn(field, 'tabular', checkCls('age_years'))} {...checkAttr('age_years')} aria-invalid={!!formState.errors.age_years} {...register('age_years')} />
        </div>
        {/* One slot for months (under 2 y) or pregnancy (F 15–49): never both, and the form never changes height. */}
        <div className="min-h-[4.75rem]">
          {showPregnant ? (
            <>
              <span className={labelCls}>{t('form.pregnant')}</span>
              <Segmented form={form} name="pregnant" check={check.has('pregnant')} options={['Y', 'N', 'unknown'] as const} />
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
          <Segmented form={form} name="sex" check={check.has('sex')} options={['M', 'F', 'Other'] as const} />
        </div>
        <div className="col-span-2">
          <span className={labelCls}>{t('form.arrival')}</span>
          <Segmented form={form} name="arrival_mode" check={check.has('arrival_mode')} options={ARRIVAL_MODES} />
        </div>
      </fieldset>

      <fieldset>
        <legend className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t('form.vitals')}</legend>
        <div className="grid grid-cols-2 gap-x-3 gap-y-3 sm:grid-cols-[1fr_1fr]">
          {VITALS.map((name) => {
            const meta = VITAL_LABELS[name]
            const reading = cleaned.readings[name]
            const hot = highlight.includes(name)
            const band = bands?.[name as BandVital]
            if (!bpVisible && name === 'bp_diastolic') return null
            if (!bpVisible && name === 'bp_systolic')
              return (
                <div key={name} className="col-span-2">
                  <button type="button" onClick={() => { setBpShown(true); requestAnimationFrame(() => setFocus('bp_systolic')) }} className="h-11 w-full rounded-lg border border-dashed hairline text-sm text-muted hover:border-accent hover:text-text">
                    {t('f.risk.bpMeasured')}
                  </button>
                </div>
              )
            return (
              <div key={name} className={cn(name === 'spo2_pct' && 'col-span-2 sm:col-span-1')}>
                <label htmlFor={name} className={labelCls}>
                  {vital(name)} <span className="font-normal">({meta.unit})</span>
                  {paeds && band && hasRule(band) && (
                    <span data-normal={name} className="ml-1 font-normal text-accent">· {t('f.risk.normalForAge', { lo: band.normal[0], hi: band.normal[1] })}</span>
                  )}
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
                <div className="mt-0.5 h-1.5">
                  {band && hasRule(band) && reading.value != null && <ZoneBar vital={name as BandVital} bands={band} value={reading.value} />}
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
        <label htmlFor="chief_complaint" className={labelCls}>{paeds ? t('f.risk.parentsWords') : t('form.complaint')}</label>
        <textarea
          id="chief_complaint"
          rows={3}
          placeholder={t('form.complaintHint')}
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
        {pregnantY && (
          <PregnancyPrompts
            complaint={complaint ?? ''}
            onAppend={addPick}
            onCheckBp={() => {
              setCheck((c) => new Set([...c, 'bp_systolic', 'bp_diastolic']))
              requestAnimationFrame(() => setFocus('bp_systolic'))
            }}
          />
        )}
        <div className="mt-2 flex flex-wrap gap-1.5" aria-label={t('form.quickPicks')}>
          <VoiceButton onText={(text) => setValue('chief_complaint', complaint ? `${complaint}, ${text}` : text, { shouldDirty: true })} />
          <IntakeSlots getValues={currentRequest} load={load} />
          {QUICK_PICKS.map((p) => {
            const label = t(`pick.${p}` as MessageKey)
            return (
              <button key={p} type="button" tabIndex={-1} onClick={() => addPick(lang === 'hi' ? label : p)} className="rounded-full border hairline px-2.5 py-1 text-xs text-muted hover:border-accent hover:text-text">
                + {label}
              </button>
            )
          })}
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="known_conditions" className={labelCls}>{t('form.conditions')}</label>
          <input id="known_conditions" autoComplete="off" placeholder={t('form.conditionsHint')} className={cn(field, checkCls('known_conditions'))} {...checkAttr('known_conditions')} {...register('known_conditions')} />
        </div>
        <div>
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor="current_medications" className={labelCls}>{t('form.medicines')}</label>
            <PrescriptionButton onDraft={fillMedicines} />
          </div>
          <input id="current_medications" autoComplete="off" placeholder={t('form.medicinesHint')} className={cn(field, checkCls('current_medications'))} {...checkAttr('current_medications')} {...register('current_medications')} />
        </div>
        <div className="sm:col-span-2">
          <label htmlFor="allergies" className={labelCls}>{t('f.meds.allergies')} <span className="font-normal">({t('f.meds.allergiesNote')})</span></label>
          <input id="allergies" autoComplete="off" maxLength={300} placeholder={t('f.meds.allergiesHint')} className={field} value={allergies} onChange={(e) => setAllergies(e.target.value)} />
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
        <Button variant="ghost" size="lg" onClick={clearForm} aria-label={t('form.clear')}>
          <Eraser aria-hidden className="size-4" /> <kbd className="tabular text-[11px]">Esc</kbd>
        </Button>
      </div>
    </form>
  )
}
