import { Printer } from 'lucide-react'
import { createPortal } from 'react-dom'
import type { LevelOrAbstain, TriageRequest, TriageResult, VitalName } from '@/api/types'
import { Button } from '@/components/ui/button'
import { levelMeta } from '@/design/levels'
import { useT } from '@/i18n'
import { g, VITAL_LABELS } from '@/lib/vitals'

interface Props {
  result: TriageResult
  record: TriageRequest
  /** The level after any nurse action (accept / escalate / override), which is what the slip shows. */
  level: LevelOrAbstain
  /** Set when a nurse changed the suggestion: the slip states both. */
  suggested?: LevelOrAbstain
}

const VITAL_ORDER: VitalName[] = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct']
const STATE: Record<string, string> = { ok: '', recovered: 'corrected', implausible: 're-measure', missing: 'not recorded' }
const SEX: Record<string, string> = { M: 'Male', F: 'Female', Other: 'Other' }

function age(record: TriageRequest): string {
  if (record.age_years < 1 && record.age_months != null) return `${record.age_months} months`
  return `${record.age_years} y`
}

function levelLine(level: LevelOrAbstain): string {
  const m = levelMeta(level)
  return level === 'ABSTAIN' ? `${m.name}` : `Level ${level} · ${m.name}`
}

/**
 * Printable triage slip (Part D spec Wave 3, "printable triage slip"). Rendered into <body> and hidden on
 * screen; the print stylesheet in index.css hides everything else, so Ctrl+P on the console prints only this.
 * Black-on-white with the level as number + name + target time, so it reads on a monochrome printer.
 */
export function TriageSlip({ result, record, level, suggested }: Props) {
  const t = useT()
  const meta = levelMeta(level)
  const ex = result.explanation
  // Hard-rule reasons are already listed under "Hard rules"; "Why" adds only the others.
  const ruled = new Set(result.rule_floor.hits.map((h) => h.reason))
  const why = (ex?.reasons ?? []).filter((r) => !ruled.has(r)).slice(0, 3)
  const printed = new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
  return createPortal(
    <div className="print-slip" aria-hidden>
      <header className="slip-head">
        <div>
          <p className="slip-brand">Nexus Triage · OPD triage slip</p>
          <p className="slip-id">{result.visit_id}</p>
        </div>
        <p className="slip-meta">Printed {printed}</p>
      </header>

      <section className="slip-level" style={{ borderColor: meta.color }}>
        <p className="slip-level-name">{levelLine(level)}</p>
        <p>
          See: <strong>{meta.target}</strong>
          {result.department && (
            <>
              {' '}· Department: <strong>{result.department}</strong>
            </>
          )}
        </p>
        {suggested != null && suggested !== level && <p>Nurse changed the suggestion ({levelLine(suggested)}).</p>}
      </section>

      <p className="slip-patient">
        {age(record)} · {SEX[record.sex] ?? record.sex}
        {record.pregnant === 'Y' && ' · pregnant'} · {record.arrival_mode}
      </p>

      {result.red_flags.length > 0 && (
        <p>
          <strong>Red flags:</strong> {result.red_flags.join(', ')}
        </p>
      )}
      {result.rule_floor.hits.length > 0 && (
        <div>
          <strong>Hard rules:</strong>
          <ul>
            {result.rule_floor.hits.map((h) => (
              <li key={h.rule_id + h.reason}>{h.reason}</li>
            ))}
          </ul>
        </div>
      )}

      {result.text.original && (
        <p>
          <strong>Complaint:</strong> {result.text.original}
        </p>
      )}

      {why.length > 0 && (
        <div>
          <strong>Why:</strong>
          <ol>
            {why.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ol>
        </div>
      )}

      <table className="slip-vitals">
        <tbody>
          <tr>
            {VITAL_ORDER.map((n) => (
              <th key={n}>{VITAL_LABELS[n].label}</th>
            ))}
          </tr>
          <tr>
            {VITAL_ORDER.map((n) => {
              const r = result.vitals.readings[n]
              const shown = r.value ?? r.raw
              return (
                <td key={n}>
                  {shown == null ? '—' : `${g(shown)} ${VITAL_LABELS[n].unit}`}
                  {STATE[r.state] && <span className="slip-note"> ({STATE[r.state]})</span>}
                </td>
              )
            })}
          </tr>
        </tbody>
      </table>

      {ex && <p>Confidence: {ex.confidence_band}</p>}

      <p className="slip-sign">Triage nurse: ____________________ &nbsp; Time: ________</p>
      <p className="slip-foot">
        {t('disclaimer')} · pipeline {result.versions.pipeline} · models {result.versions.models}
      </p>
    </div>,
    document.body,
  )
}

export function PrintSlipButton() {
  const t = useT()
  return (
    <Button variant="ghost" onClick={() => window.print()}>
      <Printer aria-hidden className="size-4" /> {t('action.print')}
    </Button>
  )
}
