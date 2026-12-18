/**
 * `/console?load=<visit_id>&recheck=1` (docs/specs/features/00-OVERALL-SPEC.md Section 4.2): fetch the
 * stored intake form (`GET /api/queue/{id}/record`) and put it in the form, keeping visit_id and
 * arrival_ts so the next triage updates the same queue row. With `recheck=1` the vitals are blanked and
 * ringed so the nurse measures them again; the submit is sent with source "recheck".
 */
import { useEffect } from 'react'
import { useSearchParams } from 'react-router'
import { get } from '@/api/client'
import type { IntakeRecord } from '@/api/types'
import { toFormValues, type IntakeInput } from './schema'
import { VITALS } from './scanDraft'

/** Form values for a re-check: the stored form with every vital blank. */
export function recheckValues(rec: IntakeRecord): IntakeInput {
  const values = toFormValues(rec)
  for (const v of VITALS) values[v] = ''
  return values
}

export function useLoadParam(onLoad: (rec: IntakeRecord, recheck: boolean) => void, onError: (visitId: string) => void): void {
  const [params, setParams] = useSearchParams()
  const visitId = params.get('load')
  const recheck = params.get('recheck') === '1'
  useEffect(() => {
    if (!visitId) return
    let cancelled = false
    get<IntakeRecord>(`/queue/${encodeURIComponent(visitId)}/record`)
      .then((rec) => {
        if (cancelled) return
        onLoad(rec, recheck)
        setParams({}, { replace: true })
      })
      .catch(() => {
        if (!cancelled) onError(visitId)
      })
    return () => {
      cancelled = true
    }
    // onLoad/onError are fresh closures each render; the request depends only on the URL.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visitId, recheck])
}
