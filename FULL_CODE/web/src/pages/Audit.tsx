import { ShieldAlert, ShieldCheck } from 'lucide-react'
import { useAudit } from '@/api/hooks'
import { localStamp } from '@/lib/time'
import { LevelBadge } from '@/components/LevelBadge'
import type { LevelOrAbstain } from '@/api/types'

const asLevel = (v: string): LevelOrAbstain | null => (v === 'ABSTAIN' ? 'ABSTAIN' : /^[1-5]$/.test(v) ? (Number(v) as LevelOrAbstain) : null)

function LevelCell({ v }: { v: string }) {
  const l = asLevel(v)
  return l == null ? <span className="text-muted">{v || '—'}</span> : <LevelBadge level={l} size="sm" />
}

/** Tamper-evident audit log (SHA-256 hash chain, backend nexus/audit.py). */
export function Component() {
  const { data, isPending, isError } = useAudit(200)
  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-center gap-4">
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">Audit log</h1>
        {data && (data.chain_valid ? (
          <span className="flex items-center gap-2 rounded-full bg-l4/12 px-3 py-1.5 text-sm text-l4"><ShieldCheck aria-hidden className="size-4" /> Chain valid ✓ · {data.n_entries} entries</span>
        ) : (
          <span role="alert" className="flex items-center gap-2 rounded-full bg-l1/15 px-3 py-1.5 text-sm text-l1"><ShieldAlert aria-hidden className="size-4" /> Chain broken: the log was edited</span>
        ))}
      </header>
      <p className="max-w-3xl text-sm text-muted">Every triage, nurse/doctor action and config reload, newest first. Each row's hash covers the previous row's hash, so editing or deleting any row breaks the chain.</p>
      {isError && <p className="text-l1">Could not load the audit log.</p>}
      <div className="overflow-x-auto rounded-[14px] border hairline">
        <table className="w-full min-w-[60rem] text-sm">
          <thead className="bg-surface text-left text-xs text-muted">
            <tr>{['#', 'Time', 'Visit', 'Role', 'Action', 'Before', 'After', 'Reason', 'Config', 'Hash'].map((h) => <th key={h} scope="col" className="px-3 py-3 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {isPending && Array.from({ length: 6 }, (_, i) => <tr key={i} className="border-t hairline"><td colSpan={10} className="px-3 py-2"><div className="skeleton h-5" /></td></tr>)}
            {data?.entries.map((e) => (
              <tr key={e.id} className="border-t hairline align-top">
                <td className="tabular px-3 py-2 text-muted">{e.id}</td>
                <td className="tabular whitespace-nowrap px-3 py-2">{localStamp(e.ts)}</td>
                <td className="tabular px-3 py-2">{e.visit_id}</td>
                <td className="px-3 py-2 capitalize">{e.actor_role}</td>
                <td className="px-3 py-2">{e.action}</td>
                <td className="px-3 py-2"><LevelCell v={e.before_level} /></td>
                <td className="px-3 py-2"><LevelCell v={e.after_level} /></td>
                <td className="max-w-72 px-3 py-2 text-muted">{e.reason || '—'}</td>
                <td className="tabular px-3 py-2 text-muted">{e.config_hash.slice(0, 8)}</td>
                <td className="tabular px-3 py-2 text-muted" title={`prev ${e.prev_hash}\nthis ${e.hash}`}>{e.hash.slice(0, 10)}…</td>
              </tr>
            ))}
            {data && data.entries.length === 0 && <tr><td colSpan={10} className="px-3 py-6 text-center text-muted">No entries yet: triage a patient on the console.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
