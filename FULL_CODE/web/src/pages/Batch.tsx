import { Download, FileSpreadsheet, UploadCloud } from 'lucide-react'
import { useRef, useState } from 'react'
import { API_URL, ApiError } from '@/api/client'
import { useBatchUpload } from '@/api/hooks'
import { FlagPill } from '@/components/FlagPill'
import { Button } from '@/components/ui/button'
import { LANE_ORDER, LEVELS } from '@/design/levels'
import { cn } from '@/lib/cn'

const COLUMNS = 'visit_id, arrival_ts, age_years, age_months, sex, pregnant, arrival_mode, bp_systolic, bp_diastolic, pulse_bpm, temp_c, spo2_pct, chief_complaint, known_conditions, current_medications'

/** Surprise-round insurance: any CSV with the pack's columns → triaged CSV + summary. */
export function Component() {
  const input = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const upload = useBatchUpload()
  const pick = (f: File | undefined) => {
    if (!f) return
    setFile(f)
    upload.mutate(f)
  }
  const s = upload.data?.summary
  const levelTotal = s ? Object.values(s.levels).reduce((a, b) => a + b, 0) || 1 : 1
  const error = upload.error instanceof ApiError ? String(upload.error.detail) : upload.error ? 'Upload failed' : null

  return (
    <div className="mx-auto max-w-[1100px] space-y-6">
      <header>
        <h1 className="flex items-center gap-3 font-display text-3xl font-semibold tracking-tight"><FileSpreadsheet aria-hidden className="size-7 text-accent" /> Batch triage</h1>
        <p className="mt-2 text-muted">Upload an intake CSV or the published KTAS research CSV. Recognised external columns are mapped automatically; import assumptions appear with the results.</p>
      </header>
      <div
        role="button"
        tabIndex={0}
        aria-label="Choose or drop a CSV file"
        onClick={() => input.current?.click()}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setDrag(true)
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDrag(false)
          pick(e.dataTransfer.files[0])
        }}
        className={cn('grid cursor-pointer place-items-center rounded-[14px] border-2 border-dashed p-12 text-center transition-colors', drag ? 'border-accent bg-accent/10' : 'hairline hover:border-text/30')}
      >
        <UploadCloud aria-hidden className={cn('size-10', drag ? 'text-accent' : 'text-muted')} />
        <p className="mt-3 font-medium">{file ? file.name : 'Drop a CSV here or click to choose'}</p>
        <p className="tabular mt-2 max-w-2xl text-xs text-muted">{COLUMNS}</p>
        <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} />
      </div>

      <div aria-live="polite">
        {upload.isPending && (
          <div className="rounded-[14px] border hairline p-5">
            <p className="text-sm">Triaging {file?.name}…</p>
            <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-track"><div className="h-full w-1/3 animate-[shimmer_1.2s_linear_infinite] rounded-full bg-gradient-to-r from-transparent via-accent to-transparent bg-[length:200%_100%]" /></div>
          </div>
        )}
        {error && <p className="rounded-xl border border-l1/40 bg-l1/10 p-3 text-sm text-l1">{error}</p>}
        {upload.data && s && (
          <section aria-label="Batch summary" className="space-y-5 rounded-[14px] border hairline bg-surface/60 p-5">
            {s.import_info?.format === 'ktas' && (
              <aside aria-label="External dataset import assumptions" className="rounded-xl border border-l2/40 bg-l2/10 p-4 text-sm">
                <h2 className="font-semibold">External KTAS import · {s.n_uploaded.toLocaleString()} source records</h2>
                <ul className="mt-2 list-disc space-y-2 pl-5">
                  {s.import_info.assumptions.map((item) => <li key={item}>{item}</li>)}
                </ul>
              </aside>
            )}
            <div className="flex flex-wrap items-center gap-6">
              <div><p className="text-xs text-muted">Rows triaged</p><p className="tabular text-3xl font-semibold">{upload.data.rows.toLocaleString()}</p></div>
              <div><p className="text-xs text-muted">Emergencies (L1–2)</p><p className="tabular text-3xl font-semibold text-l2">{s.n_emergency}</p></div>
              <div><p className="text-xs text-muted">Sent to nurse</p><p className="tabular text-3xl font-semibold text-abstain">{(s.abstain_rate * 100).toFixed(1)}%</p></div>
              <div><p className="text-xs text-muted">Rejected rows</p><p className="tabular text-3xl font-semibold">{s.n_rejected}</p></div>
              <div><p className="text-xs text-muted">Time</p><p className="tabular text-3xl font-semibold">{(s.elapsed_ms / 1000).toFixed(1)} s</p></div>
              <a href={`${API_URL}${upload.data.download_url}`} download className="ml-auto"><Button variant="primary" tabIndex={-1}><Download aria-hidden className="size-4" /> Download predictions</Button></a>
            </div>
            <div>
              <p className="mb-2 text-xs text-muted">Level mix</p>
              <div className="flex h-5 overflow-hidden rounded-full" role="img" aria-label={Object.entries(s.levels).map(([k, v]) => `${k}: ${v}`).join(', ')}>
                {LANE_ORDER.map((k) => <div key={k} style={{ width: `${((s.levels[k] ?? 0) / levelTotal) * 100}%`, backgroundColor: LEVELS[k].color }} />)}
              </div>
              <ul className="tabular mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                {LANE_ORDER.map((k) => <li key={k}><span style={{ color: LEVELS[k].color }}>●</span> {k === 'ABSTAIN' ? 'Nurse' : `L${k}`} {s.levels[k] ?? 0}</li>)}
              </ul>
            </div>
            <div className="grid gap-5 md:grid-cols-2">
              <div>
                <p className="mb-2 text-xs text-muted">Red flags found</p>
                <div className="flex flex-wrap gap-2">{Object.entries(s.red_flags).sort((a, b) => b[1] - a[1]).map(([code, n]) => <span key={code} className="inline-flex items-center gap-1"><FlagPill code={code} /><span className="tabular text-xs text-muted">{n}</span></span>)}</div>
              </div>
              <div>
                <p className="mb-2 text-xs text-muted">Departments</p>
                <ul className="tabular space-y-1 text-sm">{Object.entries(s.departments).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([d, n]) => <li key={d} className="flex justify-between"><span>{d}</span><span className="text-muted">{n}</span></li>)}</ul>
              </div>
            </div>
            {s.rejected.length > 0 && (
              <details className="text-sm"><summary className="cursor-pointer text-muted">{s.n_rejected} rejected rows</summary>
                <ul className="tabular mt-2 space-y-1 text-xs">{s.rejected.map((r) => <li key={r.row}>row {r.row} · {r.visit_id || '—'} · {r.error}</li>)}</ul>
              </details>
            )}
          </section>
        )}
      </div>
    </div>
  )
}
