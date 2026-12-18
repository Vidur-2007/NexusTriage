import { Building2, Gauge, Timer, Users } from 'lucide-react'
import type { LevelOrAbstain, QueueAction, QueueItem, TriageRequest, TriageResult, VitalName } from '@/api/types'
import { AbstainCard } from '@/components/AbstainCard'
import { ConformalSet } from '@/components/ConformalSet'
import { CostChart } from '@/components/CostChart'
import { CounterfactualList } from '@/components/CounterfactualList'
import { Link } from 'react-router'
import { FlagPill } from '@/components/FlagPill'
import { referenceHref } from '@/api/features/l1-reference'
import { RuleBanner } from './RuleBanner'
import { ZoneBar } from './ZoneBar'
import { hasRule, useVitalBands, type BandVital } from '@/api/features/l1-risk'
import { HighlightedComplaint } from '@/components/HighlightedComplaint'
import { LevelBadge } from '@/components/LevelBadge'
import { ModelVotes } from '@/components/ModelVotes'
import { ShapBars } from '@/components/ShapBars'
import { ResultSlots } from '@/components/slots/ResultSlots'
import { PrintSlipButton, TriageSlip } from '@/components/TriageSlip'
import { SimilarCases } from '@/components/SimilarCases'
import { doubtfulVitals, similarSummary } from '@/lib/result'
import { Accordion, AccordionItem } from '@/components/ui/accordion'
import { VitalChip } from '@/components/VitalChip'
import { levelMeta } from '@/design/levels'
import type { MessageKey } from '@/i18n'
import { useLabels } from '@/i18n/labels'
import { g, VITAL_LABELS } from '@/lib/vitals'
import { Actions } from './Actions'
import { TranslatedReasons } from './TranslatedReasons'
import { WhatIf } from './WhatIf'

export interface ActionNote {
  action: QueueAction
  from: LevelOrAbstain
  to: LevelOrAbstain
}

interface Props {
  result: TriageResult
  /** The request that produced `result` (what-if re-runs it with changes). */
  record: TriageRequest
  level: LevelOrAbstain
  note?: ActionNote
  focusMode: boolean
  onChanged: (item: QueueItem, action: QueueAction) => void
  onRemeasure: (vitals: VitalName[]) => void
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t hairline pt-4">
      <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{title}</h3>
      {children}
    </section>
  )
}

const BAND: Record<string, string> = { High: 'text-l4', Medium: 'text-l3', Low: 'text-l2' }
const DONE: Record<QueueAction, MessageKey> = { accept: 'result.accept', escalate: 'result.escalate', remeasure: 'result.remeasure', override: 'result.override', call: 'result.call', seen: 'result.seen' }

/** Fixed order (Part D spec, Console): rule banner, level, complaint, reasons, counterfactual, similar, details. */
export function ResultCard({ result, record, level, note, focusMode, onChanged, onRemeasure }: Props) {
  const { t, vital, levelShort } = useLabels()
  const ex = result.explanation
  const abstain = level === 'ABSTAIN'
  const meta = levelMeta(level)
  const summary = ex ? similarSummary(ex.similar_cases) : null
  const doubtful = doubtfulVitals(result)
  const actions = (
    <Actions visitId={result.visit_id} level={level} doubtful={doubtful} onChanged={onChanged} onRemeasure={onRemeasure} trailing={<PrintSlipButton />} />
  )
  const bands = useVitalBands(record.age_years, record.age_months ?? null, record.pregnant === 'Y').data
  const slip = <TriageSlip result={result} record={record} level={level} suggested={note?.from} />

  if (focusMode) {
    return (
      <div className="space-y-4">
        {abstain ? <AbstainCard result={result} /> : <LevelBadge level={level} size="lg" layoutId={`level-${result.visit_id}`} />}
        {actions}
        {slip}
      </div>
    )
  }

  return (
    <article className="space-y-5" aria-label={t('result.for', { id: result.visit_id })}>
      {slip}
      <RuleBanner floor={result.rule_floor} />

      {abstain ? (
        <AbstainCard result={result} />
      ) : (
        <div className="space-y-3">
          <LevelBadge level={level} size="lg" layoutId={`level-${result.visit_id}`} />
          {note && (
            <p className="text-sm text-muted">
              {t(DONE[note.action])}
              {note.from !== note.to && <> · {t('result.suggested', { level: levelShort(note.from) })}</>}
            </p>
          )}
          <dl className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
            <div className="flex items-center gap-1.5">
              <dt><Building2 aria-label={t('result.department')} className="size-4 text-muted" /></dt>
              <dd className="font-medium">{result.department || '—'}</dd>
            </div>
            {ex && (
              <div className="flex items-center gap-1.5">
                <dt><Gauge aria-label={t('result.confidence')} className="size-4 text-muted" /></dt>
                <dd>
                  <span className={BAND[ex.confidence_band]}>{t(`result.band.${ex.confidence_band}` as MessageKey)}</span>
                  {result.confidence != null && <span className="tabular text-muted"> · {(result.confidence * 100).toFixed(0)}%</span>}
                </dd>
              </div>
            )}
            <div className="flex items-center gap-1.5">
              <dt><Timer aria-label={t('result.latency')} className="size-4 text-muted" /></dt>
              <dd className="tabular text-muted">{result.latency_ms.toFixed(0)} ms</dd>
            </div>
          </dl>
        </div>
      )}
      {result.red_flags.length > 0 && (
        <div className="flex flex-wrap gap-2" aria-label={t('result.redFlags')}>
          {result.red_flags.map((c) => <Link key={c} to={referenceHref(c)} aria-label={`${c}: definition`} className="rounded-full"><FlagPill code={c} title={result.text.flags.find((f) => f.code === c)?.context_rule} /></Link>)}
        </div>
      )}

      {actions}

      <Section title={t('result.complaint')}>
        <HighlightedComplaint text={result.text.original} flags={result.text.flags} shap={ex?.shap_top ?? []} />
        <p className="mt-1 text-xs text-muted">
          {t('result.language', { language: result.text.language })}
          {result.text.flags.length > 0 && <> · <span className="underline decoration-l1 decoration-2 underline-offset-4">{t('result.redFlagPhrase')}</span></>}
          {ex?.shap_top.some((s) => s.span) && <> · <span className="rounded-sm bg-l2/25 px-0.5">{t('result.raises')}</span> / <span className="rounded-sm bg-l5/25 px-0.5">{t('result.lowers')}</span> {t('result.urgency')}</>}
        </p>
      </Section>

      {ex && ex.reasons.length > 0 && (
        <Section title={t('result.why')}>
          <ol className="list-inside list-decimal space-y-1 text-sm marker:text-muted">
            {ex.reasons.slice(0, 3).map((r) => <li key={r}>{r}</li>)}
          </ol>
          <TranslatedReasons reasons={ex.reasons.slice(0, 3)} />
        </Section>
      )}

      {ex && ex.counterfactuals.length > 0 && (
        <Section title={t('result.change')}>
          <CounterfactualList items={ex.counterfactuals} limit={1} />
        </Section>
      )}

      {summary && (
        <p className="flex items-center gap-2 border-t hairline pt-4 text-sm">
          <Users aria-hidden className="size-4 text-muted" /> {summary}
        </p>
      )}

      <WhatIf key={result.visit_id + result.latency_ms} record={record} result={result} />

      <ResultSlots result={result} />

      <Accordion type="multiple" className="rounded-[14px] border hairline px-4">
        <AccordionItem value="votes" title={t('result.votes')}>
          <ModelVotes model={result.model} />
          {ex && <p className="mt-1 text-xs text-muted">{ex.agreement}</p>}
        </AccordionItem>
        <AccordionItem value="cost" title={t('result.cost')}>
          <CostChart decision={result.decision} />
        </AccordionItem>
        {ex && (
          <AccordionItem value="conformal" title={t('result.conformal')}>
            <ConformalSet explanation={ex} />
          </AccordionItem>
        )}
        {ex && (
          <AccordionItem value="shap" title={t('result.shap')}>
            <ShapBars items={ex.shap_top} />
          </AccordionItem>
        )}
        {ex && ex.similar_cases.length > 0 && (
          <AccordionItem value="similar" title={t('result.similar')}>
            <SimilarCases cases={ex.similar_cases} />
          </AccordionItem>
        )}
        <AccordionItem value="vitals" title={t('result.vitals', { n: result.vitals.usable_count })}>
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr><th className="pb-1 font-medium">{t('result.vital')}</th><th className="pb-1 font-medium">{t('result.recorded')}</th><th className="pb-1 font-medium">{t('result.used')}</th><th className="pb-1 font-medium">{t('result.state')}</th></tr>
            </thead>
            <tbody>
              {(Object.keys(result.vitals.readings) as VitalName[]).map((n) => {
                const r = result.vitals.readings[n]
                return (
                  <tr key={n} className="border-t hairline">
                    <td className="py-1.5">{vital(n)}</td>
                    <td className="tabular">{r.raw == null ? '—' : g(r.raw)}</td>
                    <td className="tabular">{r.value == null ? '—' : `${g(r.value)} ${VITAL_LABELS[n].unit}`}</td>
                    <td>
                      <VitalChip reading={r} />
                      {bands?.[n as BandVital] && hasRule(bands[n as BandVital]) && r.value != null && <ZoneBar vital={n as BandVital} bands={bands[n as BandVital]} value={r.value} className="mt-1 max-w-40" />}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {result.vitals.escalate_on_doubt.map((d) => <p key={d} className="mt-2 text-xs text-abstain">{d}</p>)}
        </AccordionItem>
      </Accordion>
      <p className="tabular text-[11px] text-muted">
        {result.visit_id} · {t('result.versions', { pipeline: result.versions.pipeline, config: result.versions.config, models: result.versions.models })}
        <span className="sr-only"> · {meta.name}</span>
      </p>
    </article>
  )
}
