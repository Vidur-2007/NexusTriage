/**
 * F49 consult note template (SOAP-style): complaint, findings, plan, follow-up. Complaint and findings (the
 * vitals) are prefilled from the handover, or from the stored complaint and readings. Submitting saves the note and marks the patient seen; the server refuses (422)
 * until the required fields and the "Identity checked" tick are there. Both ticks are audited.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError, post } from '@/api/client'
import { useHandover, type CurrentPatient } from '@/api/features/l2-doctor'

import { Button } from '@/components/ui/button'
import { useT } from '@/i18n'

export const TEMPLATE_FORM_ID = 'consult-template'
const FIELDS = ['complaint', 'findings', 'plan', 'follow_up'] as const
const REQUIRED = new Set(['complaint', 'findings', 'plan'])
type Field = (typeof FIELDS)[number]

function prefill(patient: CurrentPatient, lines: string[] | undefined): string {
  const co = lines?.find((l) => l.startsWith('C/O'))
  return (co ? co.replace(/^C\/O:\s*/, '').replace(/^"|"$/g, '') : patient.complaint).slice(0, 1000)
}

const VITAL_SHORT: Record<string, [string, string]> = { pulse_bpm: ['HR', ''], temp_c: ['T', ' °C'], spo2_pct: ['SpO2', '%'] }

/** Findings start from the vitals: the handover's "Vitals:" line, else the stored readings. */
function vitalsLine(patient: CurrentPatient, lines: string[] | undefined): string {
  const v = lines?.find((l) => l.startsWith('Vitals:'))
  if (v) return v
  const by = Object.fromEntries(patient.vitals.map((x) => [x.name, x.value]))
  const parts: string[] = []
  if (by.bp_systolic != null && by.bp_diastolic != null) parts.push(`BP ${by.bp_systolic}/${by.bp_diastolic}`)
  for (const [name, [label, unit]] of Object.entries(VITAL_SHORT)) if (by[name] != null) parts.push(`${label} ${by[name]}${unit}`)
  return parts.length ? `Vitals: ${parts.join(', ')}` : ''
}

export function ConsultTemplate({ patient }: { patient: CurrentPatient }) {
  const t = useT()
  const qc = useQueryClient()
  const handover = useHandover(patient.item.visit_id)
  const [values, setValues] = useState<Partial<Record<Field, string>>>({})
  const [identity, setIdentity] = useState(false)
  const [read, setRead] = useState(false)
  const finish = useMutation({
    mutationFn: () =>
      post(`/doctor/${encodeURIComponent(patient.item.visit_id)}/finish`, {
        template: { ...Object.fromEntries(FIELDS.map((f) => [f, value(f)])) },
        checks: { identity_checked: identity, handover_read: read },
        role: 'doctor',
      }),
    onSuccess: () => {
      toast.success(t('f.doctor.seenDone', { token: patient.token }))
      for (const key of [['l2'], ['queue']]) void qc.invalidateQueries({ queryKey: key })
    },
    onError: (e) => toast.error(e instanceof ApiError ? String(e.detail) : t('f.doctor.noteFailed')),
  })
  const value = (f: Field) => values[f] ?? (f === 'complaint' ? prefill(patient, handover.data?.lines) : f === 'findings' ? vitalsLine(patient, handover.data?.lines) : '')
  const ready = [...REQUIRED].every((f) => value(f as Field).trim()) && identity

  return (
    <form id={TEMPLATE_FORM_ID} aria-label={t('f.doctor.note')} className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (ready) finish.mutate() }}>
      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{t('f.doctor.note')}</h3>
      {FIELDS.map((f) => (
        <div key={f}>
          <label htmlFor={`tpl-${f}`} className="mb-1 block text-xs font-medium text-muted">
            {t(`f.doctor.tpl.${f}`)}{REQUIRED.has(f) && <span aria-hidden> *</span>}
          </label>
          <textarea id={`tpl-${f}`} rows={f === 'follow_up' ? 1 : 2} required={REQUIRED.has(f)} aria-required={REQUIRED.has(f)} value={value(f)} onChange={(e) => setValues({ ...values, [f]: e.target.value })} className="w-full rounded-lg border hairline bg-surface p-2 text-sm focus:border-accent focus:outline-none" />
        </div>
      ))}
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" required checked={identity} onChange={(e) => setIdentity(e.target.checked)} />{t('f.doctor.tpl.identity')} <span aria-hidden>*</span></label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={read} onChange={(e) => setRead(e.target.checked)} />{t('f.doctor.tpl.handoverRead')}</label>
      <Button type="submit" variant="primary" disabled={!ready || finish.isPending}>{t('f.doctor.tpl.finish')}</Button>
      {!ready && <p className="text-xs text-muted">{t('f.doctor.tpl.required')}</p>}
    </form>
  )
}
