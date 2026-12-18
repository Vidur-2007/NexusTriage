/** "My patients today": this room's consults with call/seen times and measured minutes (real clicks). */
import { fmtConsult, hhmm, useDoctorToday } from '@/api/features/l2-doctor'
import { useLabels } from '@/i18n/labels'

export function TodayList({ room }: { room: string }) {
  const { t, levelShort } = useLabels()
  const today = useDoctorToday(room)
  const rows = today.data?.consults ?? []
  const median = today.data?.median_minutes
  return (
    <section aria-label={t('f.doctor.today')} className="rounded-[14px] border hairline bg-surface/60 p-5">
      <h2 className="mb-1 font-display text-xl font-semibold">{t('f.doctor.today')}</h2>
      {median != null && <p className="tabular mb-3 text-xs text-muted">{t('f.doctor.median', { dur: fmtConsult(median) })}</p>}
      {rows.length === 0 ? (
        <p className="text-sm text-muted">{t('f.doctor.todayEmpty')}</p>
      ) : (
        <table className="tabular w-full text-sm">
          <thead className="text-left text-xs text-muted">
            <tr>
              <th className="py-1 font-medium">{t('f.doctor.colToken')}</th>
              <th className="py-1 font-medium">{t('f.doctor.colLevel')}</th>
              <th className="py-1 font-medium">{t('f.doctor.colCalled')}</th>
              <th className="py-1 font-medium">{t('f.doctor.colSeen')}</th>
              <th className="py-1 text-right font-medium">{t('f.doctor.colMinutes')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={`${c.visit_id}-${c.called_wall}`} className="border-t hairline">
                <td className="py-1.5">#{c.token}</td>
                <td className="py-1.5">{c.level === 'ABSTAIN' ? t('override.nurseNow') : c.level ? levelShort(Number(c.level) as 1 | 2 | 3 | 4 | 5) : '–'}</td>
                <td className="py-1.5">{hhmm(c.called_wall)}</td>
                <td className="py-1.5">{c.status === 'open' ? <span className="text-accent">{t('f.doctor.inConsult')}</span> : c.status === 'missed' ? <span className="text-l3">{t('f.doctor.missed')}</span> : hhmm(c.seen_wall)}</td>
                <td className="py-1.5 text-right">{c.minutes != null ? fmtConsult(c.minutes) : '–'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
