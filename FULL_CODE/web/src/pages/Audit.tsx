import { ShieldAlert, ShieldCheck, X } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { useAuditFiltered, type AuditFilters } from '@/api/features/l3-opsextra'
import { localStamp } from '@/lib/time'
import { LevelBadge } from '@/components/LevelBadge'
import type { LevelOrAbstain } from '@/api/types'
import { useT, type MessageKey } from '@/i18n'

const asLevel = (v: string): LevelOrAbstain | null => (v === 'ABSTAIN' ? 'ABSTAIN' : /^[1-5]$/.test(v) ? (Number(v) as LevelOrAbstain) : null)

function LevelCell({ v }: { v: string }) {
  const l = asLevel(v)
  return l == null ? <span className="text-muted">{v || '—'}</span> : <LevelBadge level={l} size="sm" />
}

const COLS = ['id', 'time', 'visit', 'role', 'action', 'before', 'after', 'reason', 'config', 'hash'] as const
const field = 'h-9 rounded-lg border hairline bg-surface px-2 text-sm'

/**
 * Tamper-evident audit log (SHA-256 hash chain, backend nexus/audit.py) with filters by action, role, visit
 * and date (L3 F51). The chain check always runs over the whole log, so a filter never hides a broken chain.
 */
export function Component() {
  const t = useT()
  const [params] = useSearchParams()
  const [f, setF] = useState<AuditFilters>({ action: '', role: '', visit: params.get('visit') ?? '', date: '' })
  const { data, isPending, isError, isPlaceholderData } = useAuditFiltered(f)
  const set = (k: keyof AuditFilters) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF((p) => ({ ...p, [k]: e.target.value }))
  const any = Object.values(f).some(Boolean)
  const role = (r: string) => (t(`f.audit.role.${r}` as MessageKey) === `f.audit.role.${r}` ? r : t(`f.audit.role.${r}` as MessageKey))
  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-center gap-4">
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">{t('f.audit.title')}</h1>
        {data && (data.chain_valid ? (
          <span className="flex items-center gap-2 rounded-full bg-l4/12 px-3 py-1.5 text-sm text-l4"><ShieldCheck aria-hidden className="size-4" /> {t('f.audit.valid', { n: data.n_entries })}</span>
        ) : (
          <span role="alert" className="flex items-center gap-2 rounded-full bg-l1/15 px-3 py-1.5 text-sm text-l1"><ShieldAlert aria-hidden className="size-4" /> {t('f.audit.broken')}</span>
        ))}
      </header>
      <p className="max-w-3xl text-sm text-muted">{t('f.audit.intro')}</p>

      <form role="search" aria-label={t('f.audit.filters')} className="flex flex-wrap items-end gap-3" onSubmit={(e) => e.preventDefault()}>
        <label className="text-xs text-muted">
          <span className="mb-1 block">{t('f.audit.f.action')}</span>
          <select aria-label={t('f.audit.f.action')} value={f.action} onChange={set('action')} className={field}>
            <option value="">{t('f.audit.any')}</option>
            {data?.actions.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <label className="text-xs text-muted">
          <span className="mb-1 block">{t('f.audit.f.role')}</span>
          <select aria-label={t('f.audit.f.role')} value={f.role} onChange={set('role')} className={field}>
            <option value="">{t('f.audit.any')}</option>
            {data?.roles.map((r) => <option key={r} value={r}>{role(r)}</option>)}
          </select>
        </label>
        <label className="text-xs text-muted">
          <span className="mb-1 block">{t('f.audit.f.visit')}</span>
          <input aria-label={t('f.audit.f.visit')} value={f.visit} onChange={set('visit')} placeholder="OPD-…" className={`${field} tabular w-44`} />
        </label>
        <label className="text-xs text-muted">
          <span className="mb-1 block">{t('f.audit.f.date')}</span>
          <input type="date" aria-label={t('f.audit.f.date')} value={f.date} onChange={set('date')} className={`${field} tabular`} />
        </label>
        {any && (
          <button type="button" onClick={() => setF({ action: '', role: '', visit: '', date: '' })} className="inline-flex h-9 items-center gap-1 rounded-lg border hairline px-3 text-sm hover:border-accent">
            <X aria-hidden className="size-4" /> {t('f.audit.clear')}
          </button>
        )}
        {data && <p className="tabular ml-auto text-sm text-muted" data-audit-count aria-busy={isPlaceholderData}>{t(any ? 'f.audit.matched' : 'f.audit.showing', { n: data.entries.length, matched: data.matched, total: data.n_entries })}</p>}
      </form>

      {isError && <p className="text-l1">{t('f.audit.error')}</p>}
      <div className={`overflow-x-auto rounded-[14px] border hairline transition-opacity ${isPlaceholderData ? 'opacity-50' : ''}`}>
        <table className="w-full min-w-[60rem] text-sm">
          <thead className="bg-surface text-left text-xs text-muted">
            <tr>{COLS.map((h) => <th key={h} scope="col" className="px-3 py-3 font-medium">{t(`f.audit.col.${h}`)}</th>)}</tr>
          </thead>
          <tbody>
            {isPending && Array.from({ length: 6 }, (_, i) => <tr key={i} className="border-t hairline"><td colSpan={10} className="px-3 py-2"><div className="skeleton h-5" /></td></tr>)}
            {data?.entries.map((e) => (
              <tr key={e.id} className="border-t hairline align-top">
                <td className="tabular px-3 py-2 text-muted">{e.id}</td>
                <td className="tabular whitespace-nowrap px-3 py-2">{localStamp(e.ts)}</td>
                <td className="tabular px-3 py-2">{e.visit_id}</td>
                <td className="px-3 py-2">{role(e.actor_role)}</td>
                <td className="px-3 py-2">{e.action}</td>
                <td className="px-3 py-2"><LevelCell v={e.before_level} /></td>
                <td className="px-3 py-2"><LevelCell v={e.after_level} /></td>
                <td className="max-w-72 px-3 py-2 text-muted">{e.reason || '—'}</td>
                <td className="tabular px-3 py-2 text-muted">{e.config_hash.slice(0, 8)}</td>
                <td className="tabular px-3 py-2 text-muted" title={`prev ${e.prev_hash}\nthis ${e.hash}`}>{e.hash.slice(0, 10)}…</td>
              </tr>
            ))}
            {data && data.entries.length === 0 && <tr><td colSpan={10} className="px-3 py-6 text-center text-muted">{any ? t('f.audit.noMatch') : t('f.audit.empty')}</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
