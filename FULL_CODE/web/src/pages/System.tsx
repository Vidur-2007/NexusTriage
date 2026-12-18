/**
 * F39 system status (L3): versions, models, database (journal mode, file and WAL size), uptime, request
 * latency, disk, backups (automatic and "Back up now"), the startup integrity check, system events and
 * downtime. Restore is a manual step: docs/backup-restore.md.
 */
import { Database, HardDriveDownload } from 'lucide-react'
import { useBackup, useSystem, type SystemStatus } from '@/api/features/l3-system'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'

const bytes = (n: number) => (n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.round(n / 1e3)} kB`)
const when = (iso: string) => iso.slice(0, 19).replace('T', ' ')
const dur = (s: number) => (s >= 86400 ? `${Math.floor(s / 86400)} d ${Math.floor((s % 86400) / 3600)} h` : s >= 3600 ? `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`)

function Tile({ label, value, sub, bad }: { label: string; value: string; sub?: string; bad?: boolean }) {
  return (
    <div className="rounded-xl border hairline bg-surface/60 p-3">
      <p className="text-xs text-muted">{label}</p>
      <p className={cn('tabular mt-1 font-display text-lg font-semibold', bad && 'text-l1')}>{value}</p>
      {sub && <p className="tabular mt-0.5 truncate text-xs text-muted" title={sub}>{sub}</p>}
    </div>
  )
}

function Body({ s }: { s: SystemStatus }) {
  const t = useT()
  const backupNow = useBackup()
  const ev = (e: string) => (t(`f.system.ev.${e}` as MessageKey) === `f.system.ev.${e}` ? e : t(`f.system.ev.${e}` as MessageKey))
  return (
    <div className="space-y-5">
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label={t('f.system.models')} value={s.models_loaded ? t('f.system.loaded') : t('f.system.stub')} sub={`${s.versions.models ?? '—'} · ${t('f.system.config')} ${s.versions.config ?? '—'}`} bad={!s.models_loaded} />
        <Tile label={t('f.system.uptime')} value={dur(s.uptime_s)} sub={t('f.system.since', { at: when(s.started_at) })} />
        <Tile label={t('f.system.latency')} value={s.latency.p50_ms == null ? '—' : `${s.latency.p50_ms} / ${s.latency.p95_ms} ms`} sub={t('f.system.latencySub', { n: s.latency.window, total: s.latency.requests })} />
        <Tile label={t('f.system.integrity')} value={s.integrity ? (s.integrity.ok ? t('f.system.ok') : t('f.system.problem')) : '—'} sub={s.integrity ? `${s.integrity.mode} · ${when(s.integrity.at)}` : undefined} bad={s.integrity ? !s.integrity.ok : false} />
        <Tile label={t('f.system.db')} value={bytes(s.db_bytes)} sub={`${s.journal_mode.toUpperCase()} · WAL ${bytes(s.wal_bytes)}`} />
        <Tile label={t('f.system.disk')} value={bytes(s.disk_free_bytes)} sub={s.db_path} />
        <Tile label={t('f.system.lastBackup')} value={s.last_backup ? when(s.last_backup.at) : t('f.system.never')} sub={s.last_backup ? `${s.last_backup.file} · ${bytes(s.last_backup.size_bytes)}` : undefined} bad={!s.last_backup} />
        <Tile label={t('f.system.versions')} value={s.versions.pipeline ?? '—'} sub={`Python ${s.python} · ${Object.entries(s.packages).map(([k, v]) => `${k} ${v}`).join(' · ')}`} />
      </div>

      <section aria-label={t('f.system.backups')} className="rounded-[14px] border hairline bg-surface/60 p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="mr-auto flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted"><Database aria-hidden className="size-4" /> {t('f.system.backups')}</h2>
          <button type="button" onClick={() => backupNow.mutate()} disabled={backupNow.isPending} className="inline-flex h-9 items-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-bg disabled:opacity-50">
            <HardDriveDownload aria-hidden className="size-4" /> {t('f.system.backupNow')}
          </button>
        </div>
        <p className="mt-2 text-sm" data-backup-line>
          {s.backup_every_min > 0 ? t('f.system.auto', { min: s.backup_every_min, dir: s.backups_dir }) : t('f.system.autoOff', { dir: s.backups_dir })}
          {backupNow.isSuccess && ` ${t('f.system.done', { file: backupNow.data.file, size: bytes(backupNow.data.size_bytes), s: backupNow.data.seconds })}`}
        </p>
        {backupNow.isError && <p role="alert" className="mt-1 text-sm text-l2">{t('f.system.backupError')}</p>}
        <p className="mt-2 text-xs text-muted">{t('f.system.restoreHint')}</p>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section aria-label={t('f.system.downtime')} className="rounded-[14px] border hairline bg-surface/60 p-5">
          <h2 className="mb-3 text-xs font-medium uppercase tracking-wider text-muted">{t('f.system.downtime')}</h2>
          {s.downtime.length === 0 ? (
            <p className="text-sm text-muted">{t('f.system.noDowntime')}</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {s.downtime.map((d) => (
                <li key={d.up_at} className="tabular flex flex-wrap gap-2">
                  <span>{when(d.down_at)} → {when(d.up_at)}</span>
                  <span className="text-muted">{t('f.system.minutes', { n: d.minutes })}</span>
                  <span className={d.clean ? 'text-muted' : 'text-l3'}>{d.clean ? t('f.system.clean') : t('f.system.unclean')}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section aria-label={t('f.system.events')} className="rounded-[14px] border hairline bg-surface/60 p-5">
          <h2 className="mb-3 text-xs font-medium uppercase tracking-wider text-muted">{t('f.system.events')}</h2>
          <ul className="max-h-72 space-y-1 overflow-auto text-sm">
            {s.events.map((e) => (
              <li key={e.id} className="tabular grid grid-cols-[10rem_7rem_1fr] gap-2" data-event={e.event}>
                <span className="text-muted">{when(e.at)}</span>
                <span className={cn(e.event === 'backup_failed' && 'text-l1')}>{ev(e.event)}</span>
                <span className="truncate text-muted" title={e.detail}>{e.detail}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  )
}

export function Component() {
  const t = useT()
  const sys = useSystem()
  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header>
        <h1 className="font-display text-3xl font-semibold tracking-tight">{t('f.system.title')}</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">{t('f.system.subtitle')}</p>
      </header>
      {sys.data ? <Body s={sys.data} /> : sys.isError ? <p className="text-sm text-l2">{t('f.system.error')}</p> : <div className="skeleton h-48" aria-label={t('f.system.loading')} />}
    </div>
  )
}
