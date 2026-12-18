/** Kiosk helpers: idle reset and the problem-chip icons. */
import {
  Activity, Baby, Bandage, Bone, Brain, CircleHelp, Dog, Droplet, Eye, Flame, FlaskConical, HeartPulse, Moon,
  PersonStanding, Scan, Thermometer, Waves, Wind, Zap, type LucideIcon,
} from 'lucide-react'
import { useEffect, useRef } from 'react'

/** Calls `onIdle` after `seconds` without a tap or key press (only while `active`). */
export function useIdleReset(seconds: number, active: boolean, onIdle: () => void): void {
  const cb = useRef(onIdle)
  useEffect(() => {
    cb.current = onIdle
  })
  useEffect(() => {
    if (!active || seconds <= 0) return
    let timer = window.setTimeout(() => cb.current(), seconds * 1000)
    const poke = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => cb.current(), seconds * 1000)
    }
    const events = ['pointerdown', 'keydown', 'input'] as const
    for (const e of events) window.addEventListener(e, poke, true)
    return () => {
      window.clearTimeout(timer)
      for (const e of events) window.removeEventListener(e, poke, true)
    }
  }, [seconds, active])
}

const ICONS: Record<string, LucideIcon> = {
  chest_pain: HeartPulse, breathing: Wind, fever: Thermometer, vomiting: Waves, loose_motions: Droplet,
  headache: Brain, fits: Zap, fainting: Moon, bleeding: Droplet, injury: Bone, snake_bite: Activity,
  animal_bite: Dog, stomach_pain: Scan, burns: Flame, weak_side: PersonStanding, eye: Eye, cough: Wind,
  rash: Bandage, poison: FlaskConical, preg_bleed: Baby,
}

export function problemIcon(key: string): LucideIcon {
  return ICONS[key] ?? CircleHelp
}

const VOICE_LANG: Record<'en' | 'hi' | 'te', string> = { en: 'en', hi: 'hi', te: 'te' }

/**
 * F42: read a prompt aloud. Hindi and Telugu use a matching browser voice when there is one; otherwise the
 * English text is read (English always works). Cancels whatever was being read.
 */
export function speakPrompt(lang: 'en' | 'hi' | 'te', text: string, english: string): void {
  const synth = typeof window === 'undefined' ? undefined : window.speechSynthesis
  if (!synth || typeof SpeechSynthesisUtterance === 'undefined') return
  synth.cancel()
  const voices = synth.getVoices()
  let voice = voices.find((v) => v.lang.toLowerCase().startsWith(VOICE_LANG[lang]))
  let say = text
  if (!voice && lang !== 'en') {
    voice = voices.find((v) => v.lang.toLowerCase().startsWith('en'))
    say = english
  }
  const u = new SpeechSynthesisUtterance(say)
  if (voice) {
    u.voice = voice
    u.lang = voice.lang
  } else u.lang = 'en-IN'
  u.rate = 0.95
  synth.speak(u)
}

export const canSpeak = () => typeof window !== 'undefined' && 'speechSynthesis' in window
