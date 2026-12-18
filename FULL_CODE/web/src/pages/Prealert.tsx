/**
 * F40 ambulance pre-alert: a short form for the ambulance crew or the phone desk (ETA, age, sex, what
 * happened, vitals if known), and the list of what is on the way with a countdown and "Start triage".
 * Demo pre-alerts are labelled simulated. Owner: L1 (01-LAPTOP-1-SPEC.md F40).
 */
import { Ambulance, Send } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { etaText, prealertLine, useCreatePrealert, usePrealerts, useNow, useStartTriage, type Prealert, type PrealertIn } from '@/api/features/l1-prealert'
import { SimulatedTag } from '@/components/SimulatedTag'
import { Button } from '@/components/ui/button'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

const field = 'h-11 w-full rounded-lg border hairline bg-surface px-3 text-[15px] focus:border-accent focus:outline-none'
const labelCls = 'mb-1 block text-xs font-medium text-muted'
const VITALS = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct'] as const
type Vital = (typeof VITALS)[number]

function Row({ p, now }: { p: Prealert; now: number }) {
  const t = useT()
  const { start, pending } = useStartTriage()
  const eta = etaText(p.eta_at, now)
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-xl border hairline bg-surface/60 p-3">
      <Ambulance aria-hidden className="size-5 text-l2" />
      <span className="font-medium">{prealertLine(p)}</span>
      <span className="tabular text-sm text-muted">{eta.due ? t('f.prealert.due') : t('f.prealert.in', { eta: eta.text })}</span>
      {p.simulated && <SimulatedTag tooltip={t('f.prealert.simulatedHint')} />}
      {p.status === 'arrived' ? (
        <span className="ml-auto text-sm text-muted">{t('f.prealert.arrivedAt', { time: new Date(p.arrived_at ?? p.eta_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) })}</span>
      ) : (
        <Button variant="primary" size="sm" className="ml-auto" disabled={pending} onClick={() => start(p.id)}>{t('f.prealert.start')}</Button>
      )}
    </li>
  )
}

export function Component() {
  const t = useT()
  const role = useUi((s) => s.role)
  const list = usePrealerts('all')
  const create = useCreatePrealert()
  const now = useNow() + (list.data?.offsetMs ?? 0)
  const [eta, setEta] = useState('8')
  const [age, setAge] = useState('')
  const [sex, setSex] = useState<PrealertIn['sex'] | ''>('')
  const [what, setWhat] = useState('')
  const [vitals, setVitals] = useState<Record<Vital, string>>({ bp_systolic: '', bp_diastolic: '', pulse_bpm: '', temp_c: '', spo2_pct: '' })
  const [simulated, setSimulated] = useState(true)

  const num = (v: string) => (v.trim() === '' ? null : Number(v))
  const valid = /^\d+$/.test(eta) && /^\d+$/.test(age) && sex !== '' && what.trim().length >= 2 && VITALS.every((v) => vitals[v] === '' || Number.isFinite(Number(vitals[v])))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const chosen: PrealertIn['sex'] | '' = sex
    if (!valid || chosen === '') return
    const body: PrealertIn = { eta_min: Number(eta), age_years: Number(age), sex: chosen, what: what.trim(), simulated, role, ...Object.fromEntries(VITALS.map((v) => [v, num(vitals[v])])) }
    create.mutate(body, {
      onSuccess: (p) => {
        toast.message(t('f.prealert.sent', { line: prealertLine(p) }))
        setAge('')
        setSex('')
        setWhat('')
        setVitals({ bp_systolic: '', bp_diastolic: '', pulse_bpm: '', temp_c: '', spo2_pct: '' })
      },
      onError: (err) => toast.error(t('f.prealert.failed', { detail: err instanceof ApiError ? JSON.stringify(err.detail) : err.message })),
    })
  }

  const items = list.data?.prealerts ?? []
  const enRoute = items.filter((p) => p.status === 'en_route')
  const arrived = items.filter((p) => p.status === 'arrived').slice(-5).reverse()

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">{t('nav.prealert')}</h1>
        <p className="text-sm text-muted">{t('f.prealert.intro')}</p>
      </header>
      <div className="grid gap-8 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <form onSubmit={submit} aria-label={t('f.prealert.form')} className="space-y-4 rounded-[14px] border hairline bg-surface/50 p-5" noValidate>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label htmlFor="pa-eta" className={labelCls}>{t('f.prealert.eta')}</label>
              <input id="pa-eta" inputMode="numeric" className={cn(field, 'tabular')} value={eta} onChange={(e) => setEta(e.target.value)} />
            </div>
            <div>
              <label htmlFor="pa-age" className={labelCls}>{t('form.age')}</label>
              <input id="pa-age" inputMode="numeric" className={cn(field, 'tabular')} value={age} onChange={(e) => setAge(e.target.value)} />
            </div>
            <div>
              <label htmlFor="pa-sex" className={labelCls}>{t('form.sex')}</label>
              <select id="pa-sex" className={field} value={sex} onChange={(e) => setSex(e.target.value as PrealertIn['sex'])}>
                <option value="" />
                <option value="M">M</option>
                <option value="F">F</option>
                <option value="Other">Other</option>
              </select>
            </div>
          </div>
          <div>
            <label htmlFor="pa-what" className={labelCls}>{t('f.prealert.what')}</label>
            <textarea id="pa-what" rows={2} maxLength={300} className={cn(field, 'h-auto py-2')} value={what} onChange={(e) => setWhat(e.target.value)} />
          </div>
          <fieldset className="grid grid-cols-5 gap-2">
            <legend className={labelCls}>{t('f.prealert.vitalsIfKnown')}</legend>
            {VITALS.map((v) => (
              <div key={v}>
                <label htmlFor={`pa-${v}`} className="mb-1 block text-[11px] text-muted">{t(`vital.${v}` as 'vital.spo2_pct')}</label>
                <input id={`pa-${v}`} inputMode="decimal" className={cn(field, 'tabular px-2')} value={vitals[v]} onChange={(e) => setVitals((s) => ({ ...s, [v]: e.target.value }))} />
              </div>
            ))}
          </fieldset>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={simulated} onChange={(e) => setSimulated(e.target.checked)} /> {t('f.prealert.simulated')} <SimulatedTag tooltip={t('f.prealert.simulatedHint')} />
          </label>
          <Button type="submit" variant="primary" size="lg" className="w-full" disabled={!valid || create.isPending}>
            <Send aria-hidden className="size-4" /> {t('f.prealert.send')}
          </Button>
        </form>
        <section aria-label={t('f.prealert.onTheWay')} className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">{t('f.prealert.onTheWay')}</h2>
          {enRoute.length === 0 ? <p className="text-sm text-muted">{t('f.prealert.none')}</p> : <ul className="space-y-2">{enRoute.map((p) => <Row key={p.id} p={p} now={now} />)}</ul>}
          {arrived.length > 0 && (
            <>
              <h2 className="pt-4 text-sm font-semibold uppercase tracking-wide text-muted">{t('f.prealert.recent')}</h2>
              <ul className="space-y-2">{arrived.map((p) => <Row key={p.id} p={p} now={now} />)}</ul>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
