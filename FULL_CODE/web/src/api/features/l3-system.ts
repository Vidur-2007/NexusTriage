/** F39 system status, backups and downtime (L3). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '@/api/client'

export interface BackupInfo { path: string; file: string; size_bytes: number; at: string; seconds: number }
export interface IntegrityResult { ok: boolean; mode: string; detail: string; at: string }
export interface SystemEvent { id: number; at: string; event: string; detail: string }
export interface Downtime { down_at: string; up_at: string; minutes: number; clean: boolean }
export interface SystemStatus {
  versions: Record<string, string>
  packages: Record<string, string>
  python: string
  models_loaded: boolean
  journal_mode: string
  db_path: string
  db_bytes: number
  wal_bytes: number
  started_at: string
  uptime_s: number
  latency: { p50_ms: number | null; p95_ms: number | null; window: number; requests: number }
  disk_free_bytes: number
  backups_dir: string
  backup_every_min: number
  last_backup: BackupInfo | null
  integrity: IntegrityResult | null
  events: SystemEvent[]
  downtime: Downtime[]
}

export const SYSTEM_POLL_MS = 10_000

export const useSystem = () => useQuery({ queryKey: ['system'], queryFn: () => get<SystemStatus>('/system'), refetchInterval: SYSTEM_POLL_MS })

export function useBackup() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: () => post<BackupInfo>('/system/backup', { role: 'admin' }), onSuccess: () => qc.invalidateQueries({ queryKey: ['system'] }) })
}
