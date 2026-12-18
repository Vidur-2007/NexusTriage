/** MSW handlers for F39. Made-up status in the server's shape. */
import { http, HttpResponse } from 'msw'
import type { BackupInfo, SystemStatus } from '@/api/features/l3-system'

let backups: BackupInfo[] = []

export const mockSystem = (): SystemStatus => ({
  versions: { pipeline: 'nexus-0.4', config: 'abc123', models: 'stub' },
  packages: { fastapi: '0.115', pandas: '2.2' },
  python: '3.12.4',
  models_loaded: false,
  journal_mode: 'wal',
  db_path: 'nexus.db',
  db_bytes: 4_200_000,
  wal_bytes: 120_000,
  started_at: '2026-08-25T08:00:00',
  uptime_s: 3725,
  latency: { p50_ms: 4.1, p95_ms: 18.6, window: 2000, requests: 412 },
  disk_free_bytes: 120_000_000_000,
  backups_dir: 'backups',
  backup_every_min: 60,
  last_backup: backups.at(-1) ?? null,
  integrity: { ok: true, mode: 'full', detail: 'ok', at: '2026-08-25T08:00:01' },
  events: [
    { id: 3, at: '2026-08-25T08:00:01', event: 'integrity', detail: 'full: ok' },
    { id: 2, at: '2026-08-25T08:00:00', event: 'start', detail: 'nexus-0.4' },
    { id: 1, at: '2026-08-24T22:10:00', event: 'stop', detail: '' },
  ],
  downtime: [{ down_at: '2026-08-24T22:10:00', up_at: '2026-08-25T08:00:00', minutes: 590, clean: true }],
})

export const handlers = [
  http.get('*/api/system', () => HttpResponse.json(mockSystem())),
  http.post('*/api/system/backup', () => {
    const b: BackupInfo = { path: 'backups/nexus-mock.db', file: 'nexus-mock.db', size_bytes: 4_200_000, at: new Date().toISOString(), seconds: 0.04 }
    backups = [...backups, b]
    return HttpResponse.json(b)
  }),
]
