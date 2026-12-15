/** Level → colour / label / icon / target time (primer Section 2; policy.yaml queue_target_minutes). */
import { Activity, AlertTriangle, Clock, Hand, Leaf, Stethoscope, type LucideIcon } from 'lucide-react'
import type { LevelOrAbstain } from '@/api/types'

export type LevelKey = '1' | '2' | '3' | '4' | '5' | 'ABSTAIN'

export interface LevelMeta {
  key: LevelKey
  short: string
  name: string
  target: string
  targetMin: number | null
  color: string
  icon: LucideIcon
}

export const LEVELS: Record<LevelKey, LevelMeta> = {
  '1': { key: '1', short: 'L1', name: 'Resuscitation', target: 'Immediate', targetMin: 1, color: 'var(--color-l1)', icon: Activity },
  '2': { key: '2', short: 'L2', name: 'Emergency', target: 'Within 15 min', targetMin: 15, color: 'var(--color-l2)', icon: AlertTriangle },
  '3': { key: '3', short: 'L3', name: 'Urgent', target: 'Within 60 min', targetMin: 60, color: 'var(--color-l3)', icon: Clock },
  '4': { key: '4', short: 'L4', name: 'Less urgent', target: 'Within 2 h', targetMin: 120, color: 'var(--color-l4)', icon: Stethoscope },
  '5': { key: '5', short: 'L5', name: 'Non-urgent', target: 'Routine', targetMin: null, color: 'var(--color-l5)', icon: Leaf },
  ABSTAIN: { key: 'ABSTAIN', short: 'Nurse', name: 'Send to nurse now', target: 'Within 5 min', targetMin: 5, color: 'var(--color-abstain)', icon: Hand },
}

/** Queue lane order (backend nexus/db/queue.py): L1, nurse-now, 2, 3, 4, 5. */
export const LANE_ORDER: LevelKey[] = ['1', 'ABSTAIN', '2', '3', '4', '5']

export function levelKey(level: LevelOrAbstain | string): LevelKey {
  const k = String(level)
  if (k in LEVELS) return k as LevelKey
  throw new Error(`unknown triage level: ${k}`)
}

export const levelMeta = (level: LevelOrAbstain | string): LevelMeta => LEVELS[levelKey(level)]

/** One level more urgent (ABSTAIN → 1), as the backend's escalate action. */
export function escalated(level: LevelOrAbstain): LevelOrAbstain {
  if (level === 'ABSTAIN' || level === 1) return 1
  return (level - 1) as LevelOrAbstain
}

/** Smaller = more urgent; ABSTAIN sits between 1 and 2 like the queue. */
export function urgency(level: LevelOrAbstain): number {
  return level === 'ABSTAIN' ? 1.5 : level
}
