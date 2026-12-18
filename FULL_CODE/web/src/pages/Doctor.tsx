/**
 * F17 doctor view (L2): pick a room, see the patient called there, call next / seen / change level,
 * write a consult note, and the room's consults today. Not present and Move to another room are F31;
 * Refer (F32) opens the referral dialog; Request re-check (F33) sends a re-check task to nurses. Rooms come from tokens.yaml; doctor names are a simulated roster.
 */
import { ArrowRightLeft, BellRing, CheckCircle2, RefreshCcw, Stethoscope, UserX } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { useDoctorCurrent } from '@/api/features/l2-doctor'
import { useCreateTask } from '@/api/features/l2-tasks'
import { useCallNext, useMarkSeen, useMoveRoom, useNotPresent, useTokens } from '@/api/features/l2-tokens'
import { useL2Live } from '@/api/features/l2-waits'
import { SimulatedTag } from '@/components/SimulatedTag'
import { Button } from '@/components/ui/button'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { DoctorOverride } from './doctor/DoctorOverride'
import { PatientPanel } from './doctor/PatientPanel'
import { ReferDialog } from './referrals/ReferDialog'
import { TodayList } from './doctor/TodayList'

export function Component() {
  const t = useT()
  useL2Live()
  const tokens = useTokens()
  const rooms = tokens.data?.rooms ?? []
  const [params, setParams] = useSearchParams()
  const room = params.get('room') ?? rooms[0] ?? ''
  const current = useDoctorCurrent(room)
  const callNext = useCallNext()
  const seen = useMarkSeen()
  const missed = useNotPresent()
  const move = useMoveRoom()
  const createTask = useCreateTask()
  const patient = current.data?.patient ?? null

  const call = () =>
    callNext.mutate(
      { room, role: 'doctor' },
      {
        onSuccess: (r) => toast.success(t('f.doctor.called', { token: r.token, room: r.room })),
        onError: (e) => toast.error(e instanceof ApiError && e.status === 404 ? t('f.doctor.none') : String(e.message)),
      },
    )
  const markSeen = () =>
    patient &&
    seen.mutate(
      { visitId: patient.item.visit_id, role: 'doctor' },
      {
        onSuccess: () => toast.success(t('f.doctor.seenDone', { token: patient.token })),
        onError: (e) => toast.error(String(e.message)),
      },
    )

  const notPresent = () =>
    patient &&
    missed.mutate(
      { visitId: patient.item.visit_id, role: 'doctor' },
      {
        onSuccess: (r) =>
          r.left
            ? toast.warning(t('f.tokens.leftToast', { token: r.token }))
            : toast.success(t('f.tokens.missedToast', { token: r.token, n: r.missed_count, max: r.max_missed, min: r.recall_after_min })),
        onError: (e) => toast.error(String(e.message)),
      },
    )
  const moveTo = (to: string) =>
    patient &&
    move.mutate(
      { visitId: patient.item.visit_id, room: to, role: 'doctor' },
      {
        onSuccess: (info) => {
          toast.success(t('f.tokens.moved', { token: info.token, room: info.room }))
          setParams({ room: to }, { replace: true })
        },
        onError: (e) => toast.error(String(e.message)),
      },
    )

  const requestRecheck = () =>
    patient &&
    createTask.mutate(
      { visit_id: patient.item.visit_id, type: 'recheck', to_role: 'nurse', note: t('f.tasks.recheckNote', { room }), role: 'doctor' },
      {
        onSuccess: (task) => toast.success(t('f.tasks.recheckSent', { min: Math.round(task.minutes_left) })),
        onError: (e) => toast.error(String(e.message)),
      },
    )

  return (
    <div className="mx-auto max-w-[1440px]">
      <header className="mb-6 flex flex-wrap items-center gap-3">
        <h1 className="mr-auto flex items-center gap-2 font-display text-3xl font-semibold tracking-tight">
          <Stethoscope aria-hidden className="size-7 text-accent" /> {t('f.doctor.title')}
        </h1>
        <div role="radiogroup" aria-label={t('f.doctor.room')} className="flex rounded-lg border hairline p-1">
          {rooms.map((r) => (
            <button key={r} role="radio" aria-checked={r === room} onClick={() => setParams({ room: r }, { replace: true })} className={cn('rounded-md px-3 py-1.5 text-sm', r === room ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
              {r}
            </button>
          ))}
        </div>
        {current.data?.doctor && <span className="text-sm text-muted">{current.data.doctor}</span>}
        {tokens.data && <SimulatedTag tooltip={t('f.doctor.rosterHint')} />}
      </header>

      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_28rem]">
        <section aria-label={t('f.doctor.current')} className="rounded-[14px] border hairline bg-surface/60 p-5">
          <div className="mb-5 flex flex-wrap gap-2">
            <Button variant="primary" onClick={call} disabled={!room || callNext.isPending}>
              <BellRing aria-hidden className="size-4" /> {t('f.doctor.callNext', { room })}
            </Button>
            {patient && (
              <>
                <Button onClick={markSeen} disabled={seen.isPending}>
                  <CheckCircle2 aria-hidden className="size-4" /> {t('f.doctor.seen')}
                </Button>
                <DoctorOverride visitId={patient.item.visit_id} level={patient.item.level} onDone={() => void current.refetch()} />
                <Button variant="ghost" onClick={notPresent} disabled={missed.isPending}>
                  <UserX aria-hidden className="size-4" /> {t('f.doctor.notPresent')}
                </Button>
                {rooms.filter((r) => r !== room).map((r) => (
                  <Button key={r} variant="ghost" onClick={() => moveTo(r)} disabled={move.isPending}>
                    <ArrowRightLeft aria-hidden className="size-4" /> {t('f.tokens.moveTo', { room: r })}
                  </Button>
                ))}
                <ReferDialog visitId={patient.item.visit_id} />
                <Button variant="ghost" onClick={requestRecheck} disabled={createTask.isPending}>
                  <RefreshCcw aria-hidden className="size-4" /> {t('f.doctor.requestRecheck')}
                </Button>
              </>
            )}
          </div>
          {current.isPending ? (
            <div className="skeleton h-48" />
          ) : patient ? (
            <PatientPanel patient={patient} />
          ) : (
            <p className="py-12 text-center text-muted" data-testid="l2-doctor-free">{t('f.doctor.free', { room })}</p>
          )}
        </section>
        {room && <TodayList room={room} />}
      </div>
    </div>
  )
}
