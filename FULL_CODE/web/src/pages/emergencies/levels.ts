import type { LevelOrAbstain } from '@/api/types'

/** Backend levels are strings ("1".."5", "ABSTAIN"); the badges take numbers. */
export const asLevel = (v: string): LevelOrAbstain | null => (v === 'ABSTAIN' ? 'ABSTAIN' : /^[1-5]$/.test(v) ? (Number(v) as LevelOrAbstain) : null)

/** "12 min", "1 h 05" */
export function fmtMinutes(min: number): string {
  const m = Math.round(Math.abs(min))
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`
}
