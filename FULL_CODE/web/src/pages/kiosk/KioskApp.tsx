/**
 * F16 self-registration kiosk (full screen, touch). Language first, then age, sex, who is answering,
 * problem chips, "anything else" (typed or dictated), the consent line (F43 placeholder), then the code in
 * huge type. It never triages and never shows a level: answers become a draft the nurse loads and checks.
 * An urgent problem chip skips the rest: "Go to the nurse desk now" right away, the draft is sent with what
 * is known, and staff screens get a banner (kiosk.urgent). Untouched for idle_reset_s, it starts over.
 * F42: each prompt is read aloud ("Read aloud" toggle). F47: "Questions" opens offline answers.
 */
import { AlertTriangle, ChevronLeft, CircleHelp, Mic, RotateCcw, Square, Volume2, VolumeX } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ktr, useCreateDraft, useKioskOptions, type KioskKey, type Receipt } from '@/api/features/l2-kiosk'
import { speechCtor, useDictation } from '@/api/features/l2-voice'
import { cn } from '@/lib/cn'
import { useOnline } from '@/lib/useOnline'
import type { Lang } from '@/store/ui'
import { KioskFaq } from './KioskFaq'
import { canSpeak, problemIcon, speakPrompt, useIdleReset } from './kioskHooks'
import { NumberPad } from './NumberPad'

type Step = 'lang' | 'age' | 'sex' | 'speaker' | 'problems' | 'other' | 'consent' | 'code' | 'urgent'
const FLOW: Step[] = ['lang', 'age', 'sex', 'speaker', 'problems', 'other', 'consent']
const NATIVE: Record<Lang, string> = { te: 'తెలుగు', hi: 'हिन्दी', en: 'English' }
/** What each screen reads aloud (F42). */
const PROMPT: Partial<Record<Step, KioskKey[]>> = {
  age: ['f.kiosk.age', 'f.kiosk.ageHint'], sex: ['f.kiosk.sex'], speaker: ['f.kiosk.speaker'], problems: ['f.kiosk.problems'],
  other: ['f.kiosk.other', 'f.kiosk.otherHint'], consent: ['f.kiosk.consent'], code: ['f.kiosk.wait', 'f.kiosk.showCode'],
  urgent: ['f.kiosk.urgentTitle', 'f.kiosk.urgentBody'],
}

interface Answers {
  age: string
  sex: '' | 'M' | 'F' | 'Other'
  speaker: '' | 'self' | 'family'
  problems: string[]
  other: string
  consent: boolean
}
const EMPTY: Answers = { age: '', sex: '', speaker: '', problems: [], other: '', consent: false }

const big = 'rounded-2xl border-2 px-6 py-5 text-2xl font-semibold transition-colors'
const choice = (on: boolean) => cn(big, on ? 'border-accent bg-accent text-bg' : 'hairline bg-surface hover:border-accent')

function Next({ label, onClick, disabled = false }: { label: string; onClick: () => void; disabled?: boolean }) {
  return (
    <button type="button" disabled={disabled} onClick={onClick} className={cn(big, 'border-accent bg-accent px-12 text-bg disabled:opacity-40')}>
      {label}
    </button>
  )
}

export function KioskApp() {
  const options = useKioskOptions()
  const create = useCreateDraft()
  const online = useOnline()
  const [lang, setLang] = useState<Lang>('en')
  const [step, setStep] = useState<Step>('lang')
  const [a, setA] = useState<Answers>(EMPTY)
  const [receipt, setReceipt] = useState<Receipt | null>(null)
  const [failed, setFailed] = useState(false)
  const k = (key: KioskKey, vars?: Record<string, string | number>) => ktr(lang, key, vars)
  const [speech, setSpeech] = useState(canSpeak)
  const [faqOpen, setFaqOpen] = useState(false)

  const reset = () => {
    dictation.stop()
    setStep('lang')
    setA(EMPTY)
    setReceipt(null)
    setFailed(false)
    create.reset()
  }
  const dictation = useDictation(
    lang,
    (text) => setA((x) => ({ ...x, other: [x.other.trim(), text.trim()].filter(Boolean).join(' ').slice(0, options.data?.other_max_chars ?? 300) })),
    () => setFailed(true),
  )
  useIdleReset(options.data?.idle_reset_s ?? 60, step !== 'lang', reset)
  useEffect(() => {
    if (!speech || step === 'lang' || faqOpen) return
    const key = PROMPT[step]
    if (key) speakPrompt(lang, key.map((x) => ktr(lang, x)).join('. '), key.map((x) => ktr('en', x)).join('. '))
  }, [step, lang, speech, faqOpen])

  const send = (answers: Answers, urgent: boolean) => {
    setStep(urgent ? 'urgent' : 'code')
    setFailed(false)
    create.mutate(
      {
        lang, age_years: Number(answers.age), sex: answers.sex || 'Other', speaker: answers.speaker || 'self',
        problems: answers.problems, other_text: answers.other.trim(), consent: answers.consent,
      },
      { onSuccess: setReceipt, onError: () => setFailed(true) },
    )
  }

  const next = () => setStep(FLOW[FLOW.indexOf(step) + 1] ?? 'consent')
  const back = () => setStep(FLOW[FLOW.indexOf(step) - 1] ?? 'lang')
  const age = Number(a.age)
  const ageOk = a.age !== '' && age >= 0 && age <= (options.data?.age_range[1] ?? 120)

  const pick = (key: string, urgent: boolean) => {
    if (a.problems.includes(key)) return setA({ ...a, problems: a.problems.filter((p) => p !== key) })
    const answers = { ...a, problems: [...a.problems, key] }
    setA(answers)
    if (urgent) send(answers, true)
  }

  let body: React.ReactNode
  if (step === 'lang') {
    body = (
      <div className="flex flex-col items-center gap-8">
        <h1 className="text-center text-4xl font-semibold leading-snug">{(['te', 'hi', 'en'] as const).map((l) => ktr(l, 'f.kiosk.chooseLang')).join(' · ')}</h1>
        <div className="flex flex-wrap justify-center gap-6">
          {(options.data?.languages ?? (['te', 'hi', 'en'] as Lang[])).map((l) => (
            <button key={l} type="button" lang={l} onClick={() => { setLang(l); setStep('age') }} className={cn(big, 'min-w-60 py-10 text-5xl leading-snug hairline bg-surface hover:border-accent')}>
              {NATIVE[l]}
            </button>
          ))}
        </div>
      </div>
    )
  } else if (step === 'age') {
    body = (
      <div className="flex flex-col items-center gap-6">
        <h1 className="text-4xl font-semibold leading-snug">{k('f.kiosk.age')}</h1>
        <p className="text-lg text-muted">{k('f.kiosk.ageHint')}</p>
        <output aria-label={k('f.kiosk.age')} className="tabular min-h-24 min-w-48 rounded-2xl border-2 border-accent px-8 py-2 text-center text-7xl font-semibold">{a.age || '–'}</output>
        {a.age !== '' && !ageOk && <p className="text-xl text-l1">{k('f.kiosk.ageTooHigh')}</p>}
        <NumberPad value={a.age} onChange={(age) => setA({ ...a, age })} max={999} clearLabel={k('f.kiosk.clear')} padLabel={k('f.kiosk.numberPad')} backLabel={k('f.kiosk.backspace')} />
        <Next label={k('f.kiosk.next')} onClick={next} disabled={!ageOk} />
      </div>
    )
  } else if (step === 'sex') {
    body = (
      <div className="flex flex-col items-center gap-8">
        <h1 className="text-4xl font-semibold leading-snug">{k('f.kiosk.sex')}</h1>
        <div className="flex flex-wrap justify-center gap-5">
          {(options.data?.sex ?? []).map((s) => (
            <button key={s.value} type="button" className={cn(choice(a.sex === s.value), 'min-w-56 py-8 text-4xl leading-snug')} onClick={() => { setA({ ...a, sex: s.value }); next() }}>
              {s.label[lang]}
            </button>
          ))}
        </div>
      </div>
    )
  } else if (step === 'speaker') {
    body = (
      <div className="flex flex-col items-center gap-8">
        <h1 className="text-4xl font-semibold leading-snug">{k('f.kiosk.speaker')}</h1>
        <div className="flex flex-wrap justify-center gap-5">
          {(['self', 'family'] as const).map((s) => (
            <button key={s} type="button" className={cn(choice(a.speaker === s), 'min-w-72 py-8 text-3xl leading-snug')} onClick={() => { setA({ ...a, speaker: s }); next() }}>
              {k(s === 'self' ? 'f.kiosk.self' : 'f.kiosk.family')}
            </button>
          ))}
        </div>
      </div>
    )
  } else if (step === 'problems') {
    body = (
      <div className="flex w-full flex-col items-center gap-6">
        <h1 className="text-center text-4xl font-semibold leading-snug">{k('f.kiosk.problems')}</h1>
        <div className="grid w-full max-w-6xl grid-cols-2 gap-3 md:grid-cols-4">
          {(options.data?.problems ?? []).map((p) => {
            const Icon = problemIcon(p.key)
            const on = a.problems.includes(p.key)
            return (
              <button key={p.key} type="button" aria-pressed={on} data-key={p.key} onClick={() => pick(p.key, p.urgent)} className={cn(choice(on), 'flex items-center gap-3 px-4 py-4 text-left text-xl leading-snug')}>
                <Icon aria-hidden className="size-8 shrink-0" />
                <span>{p.label[lang]}</span>
              </button>
            )
          })}
        </div>
        <Next label={k('f.kiosk.next')} onClick={next} />
      </div>
    )
  } else if (step === 'other') {
    const canSpeak = online && !!speechCtor()
    body = (
      <div className="flex w-full max-w-3xl flex-col items-center gap-5">
        <h1 className="text-4xl font-semibold leading-snug">{k('f.kiosk.other')}</h1>
        <p className="text-lg text-muted">{k('f.kiosk.otherHint')}</p>
        <textarea
          aria-label={k('f.kiosk.other')}
          lang={lang}
          rows={3}
          maxLength={options.data?.other_max_chars ?? 300}
          value={a.other}
          onChange={(e) => setA({ ...a, other: e.target.value })}
          className="w-full rounded-2xl border-2 hairline bg-surface p-4 text-2xl leading-relaxed focus:border-accent focus:outline-none"
        />
        {dictation.listening && <p className="text-xl italic text-muted/70" aria-live="polite">{dictation.interim || k('f.kiosk.listening')}</p>}
        {failed && <p className="text-lg text-l2">{k('f.kiosk.voiceFailed')}</p>}
        <div className="flex flex-wrap items-center justify-center gap-4">
          {canSpeak && (
            <button type="button" onClick={dictation.listening ? dictation.stop : dictation.start} aria-pressed={dictation.listening} title={k('f.kiosk.speakHint')} className={cn(big, 'flex items-center gap-3', dictation.listening ? 'border-l1 text-l1' : 'hairline bg-surface')}>
              {dictation.listening ? <Square aria-hidden className="size-7" /> : <Mic aria-hidden className="size-7" />}
              {dictation.listening ? k('f.kiosk.stopSpeaking') : k('f.kiosk.speak')}
            </button>
          )}
          <Next label={k('f.kiosk.next')} onClick={() => { dictation.stop(); next() }} />
        </div>
        {canSpeak && <p className="text-sm text-muted">{k('f.kiosk.speakHint')}</p>}
      </div>
    )
  } else if (step === 'consent') {
    body = (
      <div className="flex w-full max-w-3xl flex-col items-center gap-8">
        <label className="flex cursor-pointer items-start gap-4 rounded-2xl border-2 hairline bg-surface p-6 text-2xl leading-snug">
          <input type="checkbox" checked={a.consent} onChange={(e) => setA({ ...a, consent: e.target.checked })} className="mt-1 size-8 shrink-0 accent-[var(--color-accent)]" />
          {k('f.kiosk.consent')}
        </label>
        <p className="text-lg text-muted">{k('f.kiosk.consentNote')}</p>
        <Next label={k('f.kiosk.submit')} onClick={() => send(a, false)} />
      </div>
    )
  } else if (step === 'urgent') {
    body = (
      <div role="alert" className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-8 bg-l1 p-10 text-center text-white">
        <AlertTriangle aria-hidden className="size-28" />
        <h1 className="text-7xl font-bold leading-tight">{k('f.kiosk.urgentTitle')}</h1>
        <p className="text-3xl leading-snug">{k('f.kiosk.urgentBody')}</p>
        {receipt && <p className="tabular text-6xl font-bold" data-testid="kiosk-code">{receipt.code}</p>}
        <p className="text-2xl leading-snug opacity-90">{k('f.kiosk.urgentNote')}</p>
        <button type="button" onClick={reset} className="mt-6 rounded-2xl border-2 border-white px-10 py-4 text-2xl">{k('f.kiosk.done')}</button>
      </div>
    )
  } else {
    body = (
      <div className="flex flex-col items-center gap-6 text-center">
        {failed ? (
          <p className="text-4xl font-semibold leading-snug text-l2">{k('f.kiosk.failed')}</p>
        ) : !receipt ? (
          <p className="text-3xl text-muted">{k('f.kiosk.sending')}</p>
        ) : (
          <>
            <p className="text-3xl text-muted">{k('f.kiosk.yourCode')}</p>
            <p className="tabular font-display text-[12rem] font-bold leading-none text-accent" data-testid="kiosk-code">{receipt.code}</p>
            <p className="text-4xl font-semibold leading-snug">{k('f.kiosk.wait')}</p>
            <p className="text-2xl text-muted">{k('f.kiosk.showCode')}</p>
          </>
        )}
        <button type="button" onClick={reset} className={cn(big, 'hairline mt-4 bg-surface')}>{k('f.kiosk.done')}</button>
      </div>
    )
  }

  return (
    <div lang={lang} className="flex min-h-screen flex-col bg-bg p-8 text-text">
      <header className="mb-6 flex items-center gap-4">
        {FLOW.includes(step) && step !== 'lang' && (
          <button type="button" onClick={back} className="flex items-center gap-1 rounded-xl border hairline px-4 py-3 text-xl">
            <ChevronLeft aria-hidden className="size-6" /> {k('f.kiosk.back')}
          </button>
        )}
        <p className="mr-auto text-2xl font-semibold">{step === 'lang' ? (['te', 'hi', 'en'] as const).map((l) => ktr(l, 'f.kiosk.welcome')).join(' · ') : k('f.kiosk.welcome')}</p>
        {canSpeak() && (
          <button type="button" aria-pressed={speech} onClick={() => { if (speech) window.speechSynthesis.cancel(); setSpeech(!speech) }} className="flex items-center gap-2 rounded-xl border hairline px-4 py-3 text-xl">
            {speech ? <Volume2 aria-hidden className="size-6" /> : <VolumeX aria-hidden className="size-6" />} {k('f.kiosk.readAloud')}
          </button>
        )}
        <button type="button" onClick={() => setFaqOpen(true)} className="flex items-center gap-2 rounded-xl border hairline px-4 py-3 text-xl">
          <CircleHelp aria-hidden className="size-6" /> {step === 'lang' ? (['te', 'hi', 'en'] as const).map((l) => ktr(l, 'f.kiosk.questions')).join(' · ') : k('f.kiosk.questions')}
        </button>
        {step !== 'lang' && (
          <button type="button" onClick={reset} className="flex items-center gap-2 rounded-xl border hairline px-4 py-3 text-xl">
            <RotateCcw aria-hidden className="size-5" /> {k('f.kiosk.startOver')}
          </button>
        )}
      </header>
      <main className="flex flex-1 items-center justify-center">{body}</main>
      {faqOpen && <KioskFaq lang={lang} speech={speech} onClose={() => setFaqOpen(false)} />}
      {FLOW.includes(step) && step !== 'lang' && (
        <footer className="mt-6 flex items-center justify-between text-sm text-muted">
          <span>{k('f.kiosk.idle')}</span>
          <span aria-hidden className="flex gap-1.5">{FLOW.slice(1).map((s) => <span key={s} className={cn('h-2 w-8 rounded-full', FLOW.indexOf(s) <= FLOW.indexOf(step) ? 'bg-accent' : 'bg-track')} />)}</span>
        </footer>
      )}
    </div>
  )
}
