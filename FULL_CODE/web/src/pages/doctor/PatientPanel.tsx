/** The patient in the room: token, level, complaint, handover (or the stored reasons), rules, vitals, notes. */
import { useState } from 'react'
import { toast } from 'sonner'
import { hhmm, useHandover, useSaveNote, type CurrentPatient } from '@/api/features/l2-doctor'
import { fmtMinutes } from '@/api/features/l2-waits'
import type { VitalName } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { VitalChip } from '@/components/VitalChip'
import { Button } from '@/components/ui/button'
import { useLabels } from '@/i18n/labels'
import { VITAL_LABELS } from '@/lib/vitals'
import { VisitNotes } from '@/pages/tasks/VisitNotes'

const h3 = 'mb-2 text-xs font-semibold uppercase tracking-wide text-muted'

function Handover({ patient }: { patient: CurrentPatient }) {
  const { t } = useLabels()
  const handover = useHandover(patient.item.visit_id)
  if (handover.isPending) return <div className="skeleton h-20" />
  if (handover.data) {
    return (
      <section aria-label={t('f.doctor.handover')} data-testid="l2-doctor-handover">
        <h3 className={h3}>{t('f.doctor.handover')}</h3>
        <ul className="space-y-1 text-sm">{handover.data.lines.map((l, i) => <li key={i}>{l}</li>)}</ul>
      </section>
    )
  }
  return (
    <section aria-label={t('f.doctor.reasons')} data-testid="l2-doctor-reasons">
      <h3 className={h3}>{t('f.doctor.reasons')}</h3>
      <p className="mb-2 text-xs text-muted">{t('f.doctor.handoverFallback')}</p>
      <ul className="list-disc space-y-1 pl-5 text-sm">{patient.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
    </section>
  )
}

function NoteBox({ visitId }: { visitId: string }) {
  const { t } = useLabels()
  const save = useSaveNote()
  const [text, setText] = useState('')
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        if (!text.trim()) return
        save.mutate({ visitId, text }, {
          onSuccess: () => { setText(''); toast.success(t('f.doctor.noteSaved')) },
          onError: () => toast.error(t('f.doctor.noteFailed')),
        })
      }}
    >
      <label htmlFor="doctor-note" className={h3 + ' block'}>{t('f.doctor.note')}</label>
      <textarea id="doctor-note" rows={3} value={text} maxLength={4000} placeholder={t('f.doctor.notePlaceholder')} onChange={(e) => setText(e.target.value)} className="w-full rounded-lg border hairline bg-surface p-2 text-sm focus:border-accent focus:outline-none" />
      <Button type="submit" size="sm" className="mt-2" disabled={!text.trim() || save.isPending}>{t('f.doctor.saveNote')}</Button>
    </form>
  )
}

export function PatientPanel({ patient }: { patient: CurrentPatient }) {
  const { t, vital, option } = useLabels()
  const { item } = patient
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <span className="tabular font-display text-4xl font-semibold" data-testid="l2-doctor-token">{t('f.doctor.token', { token: patient.token })}</span>
        <LevelBadge level={item.level} />
        <span className="tabular text-sm text-muted">
          {[patient.age != null ? `${patient.age} ${option(patient.sex)}` : '', t('f.doctor.inOpd', { min: fmtMinutes(item.waited_min) }), t('f.doctor.calledAt', { time: hhmm(patient.called_wall) })].filter(Boolean).join(' · ')}
        </span>
        <span className="tabular ml-auto text-xs text-muted">{item.visit_id}</span>
      </div>
      {patient.complaint && (
        <section aria-label={t('f.doctor.complaint')}>
          <h3 className={h3}>{t('f.doctor.complaint')}</h3>
          <p className="text-base">{patient.complaint}</p>
        </section>
      )}
      <Handover patient={patient} />
      <section aria-label={t('f.doctor.rules')}>
        <h3 className={h3}>{t('f.doctor.rules')}</h3>
        {patient.rule_hits.length === 0 ? (
          <p className="text-sm text-muted">{t('f.doctor.noRules')}</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {patient.rule_hits.map((h) => (
              <li key={h.rule_id}><span className="font-mono text-xs text-accent">{h.rule_id}</span> {h.reason} <span className="text-xs text-muted">({h.primer_ref})</span></li>
            ))}
          </ul>
        )}
      </section>
      <section aria-label={t('f.doctor.vitals')}>
        <h3 className={h3}>{t('f.doctor.vitals')}</h3>
        {patient.vitals.length === 0 ? (
          <p className="text-sm text-muted">{t('f.doctor.noVitals')}</p>
        ) : (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
            {patient.vitals.map((v) => {
              const meta = VITAL_LABELS[v.name as VitalName]
              return (
                <div key={v.name}>
                  <dt className="text-xs text-muted">{meta ? vital(v.name as VitalName) : v.name}</dt>
                  <dd className="tabular flex flex-wrap items-center gap-1.5 text-sm">
                    {v.value != null ? `${v.value} ${meta?.unit ?? ''}` : '–'}
                    {v.state !== 'ok' && <VitalChip reading={v} />}
                  </dd>
                </div>
              )
            })}
          </dl>
        )}
      </section>
      {patient.notes.length > 0 && (
        <section aria-label={t('f.doctor.notes')}>
          <h3 className={h3}>{t('f.doctor.notes')}</h3>
          <ul className="space-y-2 text-sm">
            {patient.notes.map((n) => <li key={n.id} className="whitespace-pre-wrap rounded-lg bg-surface/80 p-2"><span className="tabular mr-2 text-xs text-muted">{hhmm(n.created_at)}</span>{n.text}</li>)}
          </ul>
        </section>
      )}
      <VisitNotes visitId={item.visit_id} role="doctor" />
      <NoteBox visitId={item.visit_id} />
    </div>
  )
}
