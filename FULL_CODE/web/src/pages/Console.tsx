import { ClipboardPlus } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { useInjectDuplicate } from '@/api/features/l1-duplicates'
import { useSaveAllergies } from '@/api/features/l1-meds'
import { RESULT_REPLACED_EVENT, type ResultReplaced } from '@/api/features/l1-followup'
import { useDemoCases, useTriage } from '@/api/hooks'
import type { DemoCase, IntakeRecord, LevelOrAbstain, QueueAction, QueueItem, TriageRequest, TriageResult, TriageSource, VitalName } from '@/api/types'
import { FocusModeToggle } from '@/components/FocusModeToggle'
import { urgency } from '@/design/levels'
import { cn } from '@/lib/cn'
import { translate, useT } from '@/i18n'
import { useLabels } from '@/i18n/labels'
import { clearSaved } from '@/lib/offline/autosave'
import { cachedRules } from '@/lib/offline/cache'
import { addToOutbox, isUnreachable } from '@/lib/offline/outbox'
import { offlineFloor } from '@/lib/offline/rules'
import { useUi } from '@/store/ui'
import { DemoMenu } from './console/DemoMenu'
import { DemoStrip } from './console/DemoStrip'
import { MiniBar } from './console/MiniBar'
import { ScanFormButton } from './console/ScanFormButton'
import { VITALS } from './console/scanDraft'
import { IntakeForm, type IntakeFormHandle } from './console/IntakeForm'
import { recheckValues, useLoadParam } from './console/loadParam'
import { OfflineResult, type OfflineOutcome } from './console/OfflineResult'
import { usePrealertParam } from './console/prealertParam'
import { ResultCard, type ActionNote } from './console/ResultCard'
import { toFormValues, type IntakeInput } from './console/schema'

function Skeleton() {
  return (
    <div aria-hidden className="space-y-4">
      <div className="skeleton h-24 w-full" />
      <div className="skeleton h-28 w-2/3" />
      <div className="skeleton h-5 w-1/2" />
      <div className="skeleton h-16 w-full" />
      <div className="skeleton h-5 w-3/4" />
    </div>
  )
}

function Empty() {
  const t = useT()
  return (
    <div className="grid h-full min-h-[28rem] place-items-center rounded-[14px] border border-dashed hairline p-8 text-center">
      <div>
        <ClipboardPlus aria-hidden className="mx-auto size-8 text-muted" />
        <p className="mt-3 font-medium">{t('console.empty')}</p>
        <p className="mt-1 text-sm text-muted">{t('console.emptyHint')}</p>
      </div>
    </div>
  )
}

export function Component() {
  const { t, levelName, levelShort } = useLabels()
  const formRef = useRef<IntakeFormHandle>(null)
  const triage = useTriage()
  const demo = useDemoCases()
  const focusMode = useUi((s) => s.focusMode)
  const demoMode = useUi((s) => s.demoMode)
  const [result, setResult] = useState<TriageResult | null>(null)
  const [record, setRecord] = useState<TriageRequest | null>(null)
  const [level, setLevel] = useState<LevelOrAbstain | null>(null)
  const [note, setNote] = useState<ActionNote>()
  const [highlight, setHighlight] = useState<VitalName[]>([])
  const [announce, setAnnounce] = useState('')
  const [offline, setOffline] = useState<OfflineOutcome | null>(null)
  /** Same visit for a loaded demo case or a re-measure: the server updates that queue row instead of adding one. */
  const visitId = useRef<string | null>(null)
  /** A form loaded from the queue (?load=) keeps its arrival time; a re-check is sent as source "recheck". */
  const arrivalTs = useRef<string | null>(null)
  const source = useRef<TriageSource | null>(null)

  /** F29: no server. Run the cached vital rules (a floor only) and keep the form in the outbox for later. */
  const triageOffline = async (sent: TriageRequest) => {
    const cached = await cachedRules()
    const floor = cached ? offlineFloor(sent, cached.data) : null
    await addToOutbox(sent, floor?.level ?? null)
    clearSaved()
    setOffline({ level: floor?.level ?? null, hits: floor?.hits ?? [], cachedAt: cached?.saved_at ?? null })
    setAnnounce(floor && floor.level < 5 ? t('f.offline.atLeast', { n: floor.level }) : t('f.offline.title'))
    toast.warning(t('f.offline.saved'))
    visitId.current = null
    arrivalTs.current = null
    source.current = null
  }

  const saveAllergies = useSaveAllergies()

  const submit = (req: TriageRequest) => {
    setHighlight([])
    setOffline(null)
    const allergies = formRef.current?.getAllergies() ?? ''
    const sent: TriageRequest = visitId.current ? { ...req, visit_id: visitId.current } : req
    if (visitId.current && arrivalTs.current) sent.arrival_ts = arrivalTs.current
    if (visitId.current && source.current) sent.source = source.current
    triage.mutate(sent, {
      onSuccess: (r) => {
        setResult(r)
        setRecord({ ...sent, visit_id: r.visit_id })
        setLevel(r.level)
        setNote(undefined)
        clearSaved()
        // F46: the allergy field is stored apart from the intake record (never sent to the models).
        if (allergies) saveAllergies.mutate({ visitId: r.visit_id, allergies, role: useUi.getState().role }, { onError: () => toast.error(t('f.meds.saveFailed')) })
        // Never reuse an id by default: the next form may be a different patient.
        visitId.current = null
        arrivalTs.current = null
        source.current = null
        setAnnounce(r.level === 'ABSTAIN' ? t('announce.abstain') : t('announce.level', { n: r.level, name: levelName(r.level), department: r.department }))
        // Bring the level badge into view if it isn't (stacked layout on phones; a scrolled page on a 768 px projector).
        requestAnimationFrame(() => {
          const el = document.getElementById('result')
          const top = el?.getBoundingClientRect().top ?? 0
          if (el && (top < 56 || top > window.innerHeight * 0.6)) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
        })
      },
      onError: (e) => {
        void isUnreachable(e).then((down) => {
          if (down) return triageOffline(sent)
          toast.error(e instanceof ApiError ? t('triage.failed', { detail: String(e.detail) }) : t('triage.noServer'))
        })
      },
    })
  }

  const loadCase = useCallback((c: DemoCase) => {
    formRef.current?.load(toFormValues(c.record))
    visitId.current = c.record.visit_id
    arrivalTs.current = null
    source.current = null
    setResult(null)
    setLevel(null)
    setOffline(null)
    setHighlight([])
    useUi.getState().setDemoCase(c.id)
    // In demo mode the strip already says which case this is.
    if (!useUi.getState().demoMode) {
      const lang = useUi.getState().lang
      toast.message(translate(lang, 'demo.loaded', { id: c.id }), { description: translate(lang, 'demo.pressEnter', { title: c.title }) })
    }
    requestAnimationFrame(() => document.querySelector<HTMLButtonElement>('form[aria-label="Intake form"] button[type="submit"]')?.focus())
  }, [])

  /** ?load=<visit_id>[&recheck=1]: the stored form of a queued visit, for a re-check or a follow-up. */
  useLoadParam(
    (rec: IntakeRecord, recheck: boolean) => {
      formRef.current?.load(recheck ? recheckValues(rec) : toFormValues(rec), recheck ? { check: [...VITALS] } : undefined)
      visitId.current = rec.visit_id
      arrivalTs.current = rec.arrival_ts
      source.current = recheck ? 'recheck' : null
      useUi.getState().setDemoCase(null)
      setResult(null)
      setLevel(null)
      setOffline(null)
      setHighlight([])
      triage.reset()
      toast.message(t(recheck ? 'console.recheck' : 'console.loadedRecord', { id: rec.visit_id }))
      if (recheck) requestAnimationFrame(() => formRef.current?.focusVital(VITALS[0]!))
    },
    (id) => toast.error(t('console.loadFailed', { id })),
  )

  /** F40 ?prealert=<id>: an arrived ambulance pre-alert in the form (a new visit, arrival mode ambulance-referred). */
  usePrealertParam(
    (values) => {
      formRef.current?.load(values)
      visitId.current = null
      arrivalTs.current = null
      source.current = null
      useUi.getState().setDemoCase(null)
      setResult(null)
      setLevel(null)
      setOffline(null)
      triage.reset()
      toast.message(t('f.prealert.loaded'))
    },
    (id) => toast.error(t('f.prealert.loadFailed', { id })),
  )

  /** A reviewed paper-form scan pre-fills the form: a new patient, nothing submitted, vitals left blank. */
  const fillFromScan = (values: IntakeInput, check: string[]) => {
    formRef.current?.load(values, { check })
    useUi.getState().setDemoCase(null)
    visitId.current = null
    arrivalTs.current = null
    source.current = null
    setResult(null)
    setLevel(null)
    setHighlight([])
    triage.reset()
    // Vitals come from the form's staff section: go to the first one missing, else straight to Triage.
    const missing = VITALS.find((v) => !values[v].trim())
    toast.message(t(missing ? 'scan.filled' : 'scan.filledAll'))
    requestAnimationFrame(() => {
      if (missing) formRef.current?.focusVital(missing)
      else document.querySelector<HTMLButtonElement>('form[aria-label="Intake form"] button[type="submit"]')?.focus()
    })
  }

  const clear = useCallback(() => {
    formRef.current?.clear()
    useUi.getState().setDemoCase(null)
    visitId.current = null
    arrivalTs.current = null
    source.current = null
    setResult(null)
    setLevel(null)
    setOffline(null)
    setHighlight([])
    triage.reset()
  }, [triage])

  // A demo case picked in the command palette from another page.
  const pendingDemo = useUi((s) => s.pendingDemo)
  useEffect(() => {
    if (pendingDemo == null || !demo.data) return
    const c = demo.data.find((d) => d.id === pendingDemo)
    // Next frame: the form has mounted after the route transition. Clearing the request inside the
    // callback (not before it) keeps this effect's cleanup from cancelling the load.
    const id = requestAnimationFrame(() => {
      useUi.getState().setPendingDemo(null)
      if (c) loadCase(c)
    })
    return () => cancelAnimationFrame(id)
  }, [pendingDemo, demo.data, loadCase])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const { demoMode, demoCase } = useUi.getState()
      if (demoMode && e.altKey && (e.code === 'KeyN' || e.code === 'KeyP')) {
        // Step through the cases in order (e.code: Alt+N types "˜" on a Mac keyboard).
        const step = e.code === 'KeyN' ? 1 : -1
        const i = (demo.data?.findIndex((d) => d.id === demoCase) ?? -1) + step
        const c = demo.data?.[demoCase == null ? 0 : i]
        if (c) {
          e.preventDefault()
          loadCase(c)
        }
      } else if (e.altKey && /^Digit[1-8]$/.test(e.code)) {
        const c = demo.data?.[Number(e.code.slice(5)) - 1]
        if (c) {
          e.preventDefault()
          loadCase(c)
        }
      } else if (e.key === 'Enter' && !e.altKey && (document.activeElement === document.body || document.activeElement == null)) {
        // "Press Enter to triage" must work even when focus was lost (e.g. the palette closing restores it elsewhere).
        const form = document.querySelector<HTMLFormElement>('form[aria-label="Intake form"]')
        if (form && !document.querySelector('[role="dialog"]')) {
          e.preventDefault()
          form.requestSubmit()
        }
      } else if (e.key === 'Escape' && !document.querySelector('[role="dialog"]')) {
        clear()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [demo.data, loadCase, clear])

  // F13: "Use updated triage" re-triages the same visit; the card shows the new result. The queue keeps
  // the more urgent of the new and the current level, and so does the card.
  useEffect(() => {
    const onReplaced = (e: Event) => {
      const { result: r, record: rec } = (e as CustomEvent<ResultReplaced>).detail
      setResult(r)
      setRecord(rec)
      setLevel((prev) => (prev != null && urgency(prev) < urgency(r.level) ? prev : r.level))
      setNote(undefined)
      setAnnounce(r.level === 'ABSTAIN' ? t('announce.abstain') : t('announce.level', { n: r.level, name: levelName(r.level), department: r.department }))
    }
    window.addEventListener(RESULT_REPLACED_EVENT, onReplaced)
    return () => window.removeEventListener(RESULT_REPLACED_EVENT, onReplaced)
  }, [t, levelName])

  // F22 demo: the last triaged case registered again with small spelling changes (a new visit).
  const inject = useInjectDuplicate()
  const injectDuplicate = record
    ? () =>
        inject.mutate(record, {
          onSuccess: (r) => toast.message(t('f.duplicates.injected', { id: r.visit_id })),
          onError: (e) => toast.error(e instanceof ApiError ? t('triage.failed', { detail: String(e.detail) }) : t('triage.noServer')),
        })
    : undefined

  const onChanged = (item: QueueItem, action: QueueAction) => {
    if (!result) return
    setNote({ action, from: result.level, to: item.level })
    setLevel(item.level)
    if (item.level !== level) setAnnounce(t('announce.now', { level: levelShort(item.level) }))
  }

  const onRemeasure = (vitals: VitalName[]) => {
    // Re-measured vitals belong to the same visit: the next submit updates that queue row.
    if (result) visitId.current = result.visit_id
    const targets: VitalName[] = vitals.length ? vitals : ['spo2_pct']
    setHighlight(targets)
    formRef.current?.focusVital(targets[0]!)
  }

  const demoError = demo.isError ? (demo.error instanceof ApiError && demo.error.status === 503 ? t('demo.needData') : t('demo.loadFailed')) : undefined

  return (
    <div className="mx-auto min-h-[calc(100dvh-4rem)] max-w-[1440px]">
      <header className="mb-6 flex flex-wrap items-center gap-3">
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">{t('console.title')}</h1>
        <ScanFormButton onFill={fillFromScan} />
        <DemoMenu cases={demo.data} onPick={loadCase} error={demoError} onInjectDuplicate={injectDuplicate} />
        <FocusModeToggle />
      </header>
      <div className={cn('grid gap-8', focusMode ? 'lg:grid-cols-[minmax(0,28rem)_minmax(0,1fr)]' : 'lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] xl:grid-cols-[minmax(0,30rem)_minmax(0,1fr)]')}>
        <section aria-label="Intake" className="rounded-[14px] border hairline bg-surface/50 p-5">
          <IntakeForm ref={formRef} onSubmit={submit} pending={triage.isPending} highlight={highlight} />
        </section>
        <section id="result" aria-label="Result" aria-busy={triage.isPending} className="min-h-[36rem] scroll-mt-20 lg:sticky lg:top-20 lg:self-start">
          <p aria-live="polite" className="sr-only">{announce}</p>
          {triage.isPending ? <Skeleton /> : offline ? (
            <OfflineResult outcome={offline} />
          ) : result && record && level != null ? (
            <ResultCard result={result} record={record} level={level} note={note} focusMode={focusMode} onChanged={onChanged} onRemeasure={onRemeasure} />
          ) : (
            <Empty />
          )}
        </section>
      </div>
      {demoMode ? <DemoStrip cases={demo.data} level={result ? level : null} onPick={loadCase} /> : <MiniBar level={triage.isPending ? null : level} targetId="result" />}
      {demoMode && <div aria-hidden className="h-28" />}
    </div>
  )
}
