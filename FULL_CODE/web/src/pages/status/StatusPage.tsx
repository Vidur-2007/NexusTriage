/**
 * F30 patient status page (`/status/<token>`, phone, no sign-in). Shows the patient's own token: people
 * ahead and the F4 wait band, the room once called, "please come to the desk" after a miss, the rooms now
 * calling, the likely department with simulated directions (only after the nurse accepted the triage), and
 * a three-question feedback form after the visit. Never a complaint, level or flag: the API has no field
 * for them. `/status/find` asks for the token number (the display's QR code opens it).
 * `?print=1` renders the F50 58 mm token slip instead.
 */
import { deptName } from '@/api/features/l2-departments'
import { BellRing, Frown, Meh, MapPin, Smile } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { ApiError } from '@/api/client'
import { str, usePatientStatus, useSendFeedback, type FeedbackIn, type PatientStatus } from '@/api/features/l2-status'
import { roomLabel } from '@/api/features/l2-tokens'
import { cn } from '@/lib/cn'
import { PrintSlip } from './PrintSlip'
import type { Lang } from '@/store/ui'

const LANGS: { lang: Lang; label: string }[] = [
  { lang: 'te', label: 'తెలుగు' },
  { lang: 'hi', label: 'हिन्दी' },
  { lang: 'en', label: 'English' },
]
const LANG_KEY = 'nexus-status-lang'

function initialLang(param: string | null): Lang {
  const pick = (v: string | null | undefined): Lang | null => (v === 'en' || v === 'hi' || v === 'te' ? v : null)
  let saved: string | null = null
  try {
    saved = localStorage.getItem(LANG_KEY)
  } catch {
    /* private mode */
  }
  const nav = typeof navigator === 'undefined' ? '' : navigator.language.slice(0, 2)
  return pick(param) ?? pick(saved) ?? pick(nav) ?? 'en'
}

const card = 'rounded-2xl border hairline bg-surface/70 p-5'

function Feedback({ status, lang }: { status: PatientStatus; lang: Lang }) {
  const send = useSendFeedback(status.token, status.date)
  const [answers, setAnswers] = useState<Partial<Record<'wait' | 'staff' | 'clear', 1 | 2 | 3>>>({})
  const [comment, setComment] = useState('')
  const [complaint, setComplaint] = useState(false)
  const s = (k: Parameters<typeof str>[1], v?: Record<string, string | number>) => str(lang, k, v)
  if (send.isSuccess) return <p className={cn(card, 'text-lg')} role="status">{s('f.status.thanks')}</p>
  if (!status.feedback_open) return null // already given (the refetch after sending also lands here)
  const ready = answers.wait && answers.staff && answers.clear
  const faces = [
    { v: 1, icon: Frown, label: s('f.status.bad'), on: 'bg-l1 text-white' },
    { v: 2, icon: Meh, label: s('f.status.ok'), on: 'bg-l3 text-bg' },
    { v: 3, icon: Smile, label: s('f.status.good'), on: 'bg-l4 text-bg' },
  ] as const
  return (
    <form
      className={cn(card, 'space-y-4')}
      aria-label={s('f.status.feedbackTitle')}
      onSubmit={(e) => {
        e.preventDefault()
        if (ready) send.mutate({ ...(answers as Pick<FeedbackIn, 'wait' | 'staff' | 'clear'>), comment: comment.trim(), complaint, lang })
      }}
    >
      <h2 className="text-xl font-semibold">{s('f.status.feedbackTitle')}</h2>
      {(['wait', 'staff', 'clear'] as const).map((q) => (
        <fieldset key={q}>
          <legend className="mb-2 text-sm">{s(q === 'wait' ? 'f.status.qWait' : q === 'staff' ? 'f.status.qStaff' : 'f.status.qClear')}</legend>
          <div className="grid grid-cols-3 gap-2">
            {faces.map(({ v, icon: Icon, label, on }) => (
              <button key={v} type="button" aria-pressed={answers[q] === v} aria-label={`${label}`} onClick={() => setAnswers((a) => ({ ...a, [q]: v }))} className={cn('flex flex-col items-center gap-1 rounded-xl border hairline py-3 text-xs', answers[q] === v ? on : 'bg-surface')}>
                <Icon aria-hidden className="size-7" />
                {label}
              </button>
            ))}
          </div>
        </fieldset>
      ))}
      <label className="block text-sm">
        {s('f.status.comment')}
        <textarea rows={2} maxLength={300} value={comment} onChange={(e) => setComment(e.target.value)} className="mt-1 w-full rounded-xl border hairline bg-surface p-2 text-base" />
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={complaint} onChange={(e) => setComplaint(e.target.checked)} className="size-5" />
        {s('f.status.complaint')}
      </label>
      {send.isError && <p role="alert" className="text-sm text-l1">{s('f.status.sendFailed')}</p>}
      <button type="submit" disabled={!ready || send.isPending} className="h-12 w-full rounded-xl bg-accent font-medium text-bg disabled:opacity-40">{s('f.status.send')}</button>
    </form>
  )
}

function StateCard({ st, lang }: { st: PatientStatus; lang: Lang }) {
  const s = (k: Parameters<typeof str>[1], v?: Record<string, string | number>) => str(lang, k, v)
  if (st.state === 'called')
    return (
      <div role="alert" className="rounded-2xl bg-amber-300 p-5 text-black">
        <p className="flex items-center gap-2 text-3xl font-bold leading-snug"><BellRing aria-hidden className="size-8 shrink-0" />{s('f.status.called', { room: roomLabel(lang, st.room) })}</p>
      </div>
    )
  if (st.state === 'missed')
    return <p role="alert" className="rounded-2xl bg-amber-300 p-5 text-xl font-semibold leading-snug text-black">{s('f.status.missed')}</p>
  if (st.state === 'seen') return <p className={cn(card, 'text-xl')}>{s('f.status.seen')}</p>
  if (st.state === 'left') return <p className={cn(card, 'text-lg')}>{s('f.status.left')}</p>
  return (
    <div className={cn(card, 'space-y-2')}>
      <p className="text-xl font-semibold">{s('f.status.waiting')}</p>
      {st.people_ahead !== null && <p className="text-lg">{st.people_ahead === 0 ? s('f.status.aheadNone') : s('f.status.ahead', { n: st.people_ahead })}</p>}
      {st.wait && (
        <>
          <p className="tabular text-lg" data-testid="status-wait">{s('f.status.wait', { p50: Math.round(st.wait.p50), p10: Math.round(st.wait.p10), p90: Math.round(st.wait.p90) })}</p>
          <p className="text-xs text-muted">{s('f.status.waitNote')}</p>
        </>
      )}
      {st.delay_reasons.length > 0 && (
        <div data-testid="status-reasons" className="border-t hairline pt-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">{s('f.status.why')}</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm">
            {st.delay_reasons.map((r, i) => (
              <li key={i}>
                {r.code === 'emergencies_ahead'
                  ? s('f.status.reasonEmergencies', { n: r.n ?? 0 })
                  : r.code === 'room_on_break'
                    ? s('f.status.reasonBreak', { room: roomLabel(lang, r.room) })
                    : s('f.status.reasonBusier', { day: s(`f.status.day${r.weekday ?? 0}` as Parameters<typeof str>[1]), hour: String(r.hour ?? 0).padStart(2, '0') })}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function StatusPage() {
  const { token: raw = '' } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [lang, setLangState] = useState<Lang>(() => initialLang(params.get('lang')))
  const [typed, setTyped] = useState('')
  const token = /^\d{1,5}$/.test(raw) ? Number(raw) : null
  const date = params.get('date') ?? undefined
  const status = usePatientStatus(token, date)
  const s = (k: Parameters<typeof str>[1], v?: Record<string, string | number>) => str(lang, k, v)
  const setLang = (l: Lang) => {
    setLangState(l)
    try {
      localStorage.setItem(LANG_KEY, l)
    } catch {
      /* private mode */
    }
  }
  const st = status.data
  if (params.get('print') && token !== null) {
    return <PrintSlip token={token} date={st?.date ?? date ?? new Date().toISOString().slice(0, 10)} auto={params.get('print') === '1'} />
  }
  const active = st && (st.state === 'waiting' || st.state === 'called' || st.state === 'missed')

  return (
    <div lang={lang} className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 bg-bg p-4 text-text">
      <header className="flex items-center justify-between gap-2">
        <h1 className="text-lg font-semibold">{s('f.status.title')}</h1>
        <div role="radiogroup" aria-label={s('f.status.language')} className="flex gap-1">
          {LANGS.map((l) => (
            <button key={l.lang} type="button" role="radio" aria-checked={lang === l.lang} lang={l.lang} onClick={() => setLang(l.lang)} className={cn('rounded-full border px-2.5 py-1 text-xs', lang === l.lang ? 'border-accent bg-accent text-bg' : 'hairline text-muted')}>
              {l.label}
            </button>
          ))}
        </div>
      </header>

      {token === null ? (
        <form className={cn(card, 'space-y-3')} onSubmit={(e) => { e.preventDefault(); if (/^\d{1,5}$/.test(typed)) navigate(`/status/${typed}${date ? `?date=${date}` : ''}`) }}>
          <label className="block text-lg font-semibold" htmlFor="status-token">{s('f.status.enter')}</label>
          <input id="status-token" inputMode="numeric" pattern="\d*" maxLength={5} value={typed} onChange={(e) => setTyped(e.target.value.replace(/\D/g, ''))} className="tabular h-14 w-full rounded-xl border hairline bg-surface px-4 text-3xl" />
          <button type="submit" className="h-12 w-full rounded-xl bg-accent font-medium text-bg">{s('f.status.open')}</button>
        </form>
      ) : status.isError ? (
        <p className={cn(card)} role="alert">
          {status.error instanceof ApiError && status.error.status === 404 ? s('f.status.notFound', { token }) : String(status.error.message)}
        </p>
      ) : !st ? (
        <div className="skeleton h-40" />
      ) : (
        <>
          <p className="tabular text-center font-display text-6xl font-bold" data-testid="status-token">{s('f.status.token', { token: st.token })}</p>
          <StateCard st={st} lang={lang} />
          {active && (
            <section className={card} aria-label={s('f.status.nowCalling')}>
              <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">{s('f.status.nowCalling')}</h2>
              {st.now_calling.length === 0 ? (
                <p className="text-muted">{s('f.status.nobodyCalled')}</p>
              ) : (
                <ul className="space-y-1">
                  {st.now_calling.map((c) => (
                    <li key={c.room} className="tabular text-lg">{s('f.status.token', { token: c.token })} → {roomLabel(lang, c.room)}</li>
                  ))}
                </ul>
              )}
            </section>
          )}
          {st.department && (
            <section className={card} data-testid="status-directions">
              <p className="flex items-start gap-2 text-base"><MapPin aria-hidden className="mt-0.5 size-5 shrink-0 text-accent" />{s('f.status.goTo', { department: deptName(lang, st.department) })}</p>
              {st.directions && <p className="mt-1 pl-7 text-base font-semibold">{s('f.status.where', { room: st.directions.room, where: st.directions[lang] })}</p>}
              <p className="mt-2 pl-7 text-xs text-muted">{s('f.status.simulated')}</p>
            </section>
          )}
          {(st.state === 'seen' || st.state === 'left') && <Feedback status={st} lang={lang} />}
          {active && <p className="text-center text-base font-semibold">{s('f.status.feelWorse')}</p>}
          <p className="mt-auto text-center text-xs text-muted">{s('f.status.updated', { time: st.updated_at.slice(11, 16) })}</p>
        </>
      )}
    </div>
  )
}
