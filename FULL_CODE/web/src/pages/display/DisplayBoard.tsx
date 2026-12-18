/**
 * F6 waiting-area display (L2), full screen and readable at 5 m: "Now calling: Token 47 → Room 2" rotating
 * through English, Telugu and Hindi; the next tokens; the "emergencies first" line in all three languages;
 * a clock. Tokens and rooms only: the payload has no complaint, level or flag. Refreshes on token feed
 * events, with a 5 s poll as the fallback. Optional chime and speech, switched on by a tap
 * because browsers only play sound after a user gesture.
 * F31: "Token 47 missed, please come to the desk" lines. F30: a QR code opening the phone status page
 * (`/status/find` on VITE_PUBLIC_URL: the patient types their token there).
 */
import { useState } from 'react'
import { useFeed } from '@/api/feed'
import { statusUrl } from '@/api/features/l2-status'
import { roomLabel, tr, useDisplay, type DisplayPayload } from '@/api/features/l2-tokens'
import { QrCode } from '@/pages/status/QrCode'
import type { Lang } from '@/store/ui'
import { callKey, useAnnouncer, useClock, useRotatingLang } from './displayHooks'

const STALE_MS = 20_000

const pad = (n: number) => String(n).padStart(2, '0')

export function DisplayView({ payload, lang, now, stale }: { payload: DisplayPayload | undefined; lang: Lang; now: Date; stale: boolean }) {
  const calling = payload?.now_calling ?? []
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-black px-[3vw] py-[2vw] text-white" data-testid="display">
      <header className="flex items-baseline justify-between gap-6">
        <h1 className="text-[2.4vw] font-semibold text-neutral-300">{tr(lang, 'f.tokens.title')}</h1>
        <time className="font-mono text-[3.4vw] font-bold tabular-nums" aria-label="clock">
          {pad(now.getHours())}:{pad(now.getMinutes())}:{pad(now.getSeconds())}
        </time>
      </header>

      <main className="mt-[0.5vw] flex min-h-0 flex-1 flex-col justify-start gap-[1vw] overflow-hidden [&>*]:shrink-0" aria-live="polite">
        <p className="text-[3vw] font-bold uppercase tracking-wide text-amber-300" lang={lang}>
          {tr(lang, 'f.tokens.nowCalling')}
        </p>
        {calling.length === 0 ? (
          <p className="text-[4vw] text-neutral-200" lang={lang}>
            {tr(lang, 'f.tokens.noneCalled')}
          </p>
        ) : (
          <ul className="grid gap-[1vw]">
            {calling.map((c) => (
              <li key={callKey(c)} className="flex flex-wrap items-baseline gap-x-[3vw] rounded-2xl border-4 border-amber-300 px-[2vw] pt-[1.1vw] pb-[0.2vw]">
                <span className="text-[5.6vw] font-black leading-[1.25] tabular-nums" lang={lang}>
                  {tr(lang, 'f.tokens.token', { token: c.token })}
                </span>
                <span className="text-[4.3vw] font-bold leading-[1.25] text-amber-300" lang={lang}>
                  → {roomLabel(lang, c.room)}
                </span>
              </li>
            ))}
          </ul>
        )}
        {payload && payload.next_tokens.length > 0 && (
          <div className="flex flex-nowrap items-baseline gap-[1.2vw] overflow-hidden">
            <span className="text-[2.4vw] font-semibold text-neutral-300" lang={lang}>
              {tr(lang, 'f.tokens.next')}:
            </span>
            {payload.next_tokens.map((t) => (
              <span key={t} className="rounded-xl bg-neutral-800 shrink-0 px-[0.8vw] text-[2.6vw] font-bold tabular-nums">
                {t}
              </span>
            ))}
          </div>
        )}
        {payload && payload.missed.length > 0 && (
          <ul className="space-y-[0.3vw]" data-testid="display-missed">
            {payload.missed.map((t) => (
              <li key={t} className="text-[2.2vw] font-bold leading-snug text-orange-300" lang={lang}>
                {tr(lang, 'f.tokens.missed', { token: t })}
              </li>
            ))}
          </ul>
        )}
        {payload && (
          <p className="text-[2vw] text-neutral-300" lang={lang}>
            {tr(lang, 'f.tokens.waiting', { n: payload.waiting })}
            {payload.typical_wait_min !== null &&
              ` · ${tr(lang, 'f.tokens.typicalWait', { min: Math.round(payload.typical_wait_min) })}`}
          </p>
        )}
      </main>

      <footer className="mt-[1vw] flex shrink-0 items-end gap-[2vw] border-t-2 border-neutral-700 pt-[1vw]">
        <div className="min-w-0 flex-1 space-y-[0.4vw]">
          {(['en', 'te', 'hi'] as const).map((l) => (
            <p key={l} lang={l} className="text-[1.9vw] font-semibold leading-snug text-white">
              {tr(l, 'f.tokens.emergencyFirst')}
            </p>
          ))}
          <p className="text-[1.2vw] text-neutral-500">{tr('en', 'f.tokens.simulatedRooms')}</p>
          {stale && (
            <p role="status" className="text-[1.6vw] font-bold text-red-400">
              {tr('en', 'f.tokens.stale')}
            </p>
          )}
        </div>
        <figure className="flex shrink-0 flex-col items-center gap-[0.3vw] pb-[2.4vw]">
          <QrCode url={statusUrl('find')} size={120} label={tr(lang, 'f.tokens.scan')} className="h-[8vw] w-[8vw]" />
          <figcaption className="max-w-[12vw] text-center text-[1vw] leading-tight text-neutral-300" lang={lang}>{tr(lang, 'f.tokens.scan')}</figcaption>
        </figure>
      </footer>
    </div>
  )
}

export function DisplayBoard() {
  const { data, dataUpdatedAt, isError, refetch } = useDisplay()
  useFeed(() => void refetch(), ['tokens.*', 'remove'])
  const now = useClock()
  const lang = useRotatingLang(data?.rotate_languages_s ?? 8)
  const [sound, setSound] = useState(false)
  useAnnouncer(data, sound)
  const stale = isError || (dataUpdatedAt > 0 && now.getTime() - dataUpdatedAt > STALE_MS)
  return (
    <div className="relative">
      <DisplayView payload={data} lang={lang} now={now} stale={stale} />
      {data?.announce !== false && (
        <button
          type="button"
          onClick={() => setSound((s) => !s)}
          className="absolute right-[3vw] bottom-[1vw] rounded-lg border border-neutral-600 px-3 py-1 text-sm text-neutral-300 hover:bg-neutral-800 focus-visible:outline-2 focus-visible:outline-amber-300"
          aria-pressed={sound}
        >
          {tr('en', sound ? 'f.tokens.soundOff' : 'f.tokens.soundOn')}
        </button>
      )}
    </div>
  )
}
