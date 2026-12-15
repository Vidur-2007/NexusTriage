/** Small derivations from a TriageResult shared by the console components. */
import type { SimilarCase, TriageResult, VitalName } from '@/api/types'

export function similarSummary(cases: SimilarCase[]): string | null {
  if (!cases.length) return null
  const e = cases.filter((c) => c.level <= 2).length
  return `${e} of ${cases.length} similar past visits ${e === 1 ? 'was an emergency' : 'were emergencies'}`
}

/** Vitals the server marked implausible: the nurse is asked to re-measure these. */
export function doubtfulVitals(r: TriageResult): VitalName[] {
  return (Object.keys(r.vitals.readings) as VitalName[]).filter((n) => r.vitals.readings[n].state === 'implausible')
}
