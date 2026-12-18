/** Display hooks (F6, L2): language rotation, the clock, and the optional chime and speech announcements. */
import { useEffect, useRef, useState } from 'react'
import { DISPLAY_LANGS, roomLabel, tr, type DisplayPayload, type NowCalling } from '@/api/features/l2-tokens'
import type { Lang } from '@/store/ui'

export function useRotatingLang(seconds: number, langs: readonly Lang[] = DISPLAY_LANGS): Lang {
  const [i, setI] = useState(0)
  useEffect(() => {
    const id = window.setInterval(() => setI((n) => (n + 1) % langs.length), Math.max(seconds, 1) * 1000)
    return () => window.clearInterval(id)
  }, [seconds, langs.length])
  return langs[i] ?? 'en'
}

export function useClock(): Date {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(id)
  }, [])
  return now
}

export const callKey = (c: NowCalling) => `${c.token}|${c.room}|${c.called_at}`

function chime() {
  const Ctx = window.AudioContext
  if (!Ctx) return
  const ctx = new Ctx()
  ;[880, 660].forEach((freq, i) => {
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.frequency.value = freq
    gain.gain.setValueAtTime(0.25, ctx.currentTime + i * 0.35)
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.35 + 0.3)
    osc.connect(gain).connect(ctx.destination)
    osc.start(ctx.currentTime + i * 0.35)
    osc.stop(ctx.currentTime + i * 0.35 + 0.32)
  })
  window.setTimeout(() => void ctx.close(), 1200)
}

const SPEECH_LANG: Record<Lang, string> = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN' }

/** English always; Hindi and Telugu only when the browser has a voice for them. */
export function speak(call: NowCalling) {
  const synth = window.speechSynthesis
  if (!synth) return
  const voices = synth.getVoices()
  for (const lang of DISPLAY_LANGS) {
    const voice = voices.find((v) => v.lang.toLowerCase().startsWith(lang))
    if (lang !== 'en' && !voice) continue
    const u = new SpeechSynthesisUtterance(tr(lang, 'f.l2-tokens.announce', { token: call.token, room: roomLabel(lang, call.room) }))
    u.lang = SPEECH_LANG[lang]
    if (voice) u.voice = voice
    synth.speak(u)
  }
}

/** Announces calls that appear after the first load (the backlog on screen is not re-announced). */
export function useAnnouncer(payload: DisplayPayload | undefined, enabled: boolean) {
  const seen = useRef<Set<string> | null>(null)
  useEffect(() => {
    if (!payload) return
    const keys = payload.now_calling.map(callKey)
    if (seen.current === null) {
      seen.current = new Set(keys)
      return
    }
    const fresh = payload.now_calling.filter((c) => !seen.current?.has(callKey(c)))
    keys.forEach((k) => seen.current?.add(k))
    if (!enabled || !payload.announce || fresh.length === 0) return
    chime()
    fresh.forEach(speak)
  }, [payload, enabled])
}
