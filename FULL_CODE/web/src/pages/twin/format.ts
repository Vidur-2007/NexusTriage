/** Shared formatting for the scenario lab. */
import type { Candidate } from '@/api/features/l3-twin'
import { useT } from '@/i18n'

export const fmtMin = (v: number | null | undefined) => (v == null ? '—' : v < 10 ? v.toFixed(1) : v.toFixed(0))

/** "2 all day, 3 from 09:00 to 12:00" in the reader's language (the server's label is English). */
export function useRosterLabel() {
  const t = useT()
  return (c: Pick<Candidate, 'doctors' | 'roster'>) => {
    const b = c.roster[0]
    return b ? t('f.twin.rosterExtra', { base: c.doctors, n: b.doctors, from: b.start, to: b.end }) : t('f.twin.rosterAllDay', { n: c.doctors })
  }
}
