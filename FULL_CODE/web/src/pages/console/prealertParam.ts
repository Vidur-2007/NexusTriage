/**
 * F40 `/console?prealert=<id>`: "Start triage" on an arrived ambulance pre-alert opens the console with
 * what the crew sent (age, sex, what happened, vitals if known) in the form, arrival mode
 * `ambulance-referred`. A new visit: the nurse checks every field and triages as usual. Owner: L1.
 */
import { useEffect } from 'react'
import { useSearchParams } from 'react-router'
import { getPrealert, type Prealert } from '@/api/features/l1-prealert'
import { EMPTY_FORM, type IntakeInput } from './schema'

const s = (v: number | null | undefined) => (v == null ? '' : String(v))

/** Form values for an arrived pre-alert. */
export function prealertValues(p: Prealert): IntakeInput {
  return {
    ...EMPTY_FORM,
    age_years: String(p.age_years),
    sex: p.sex as IntakeInput['sex'],
    arrival_mode: 'ambulance-referred',
    chief_complaint: p.what,
    bp_systolic: s(p.bp_systolic),
    bp_diastolic: s(p.bp_diastolic),
    pulse_bpm: s(p.pulse_bpm),
    temp_c: s(p.temp_c),
    spo2_pct: s(p.spo2_pct),
  }
}

export function usePrealertParam(onLoad: (values: IntakeInput, p: Prealert) => void, onError: (id: string) => void): void {
  const [params, setParams] = useSearchParams()
  const id = params.get('prealert')
  useEffect(() => {
    if (!id) return
    let cancelled = false
    getPrealert(id)
      .then((p) => {
        if (cancelled) return
        onLoad(prealertValues(p), p)
        setParams({}, { replace: true })
      })
      .catch(() => {
        if (!cancelled) onError(id)
      })
    return () => {
      cancelled = true
    }
    // onLoad/onError are fresh closures each render; the request depends only on the URL.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])
}
