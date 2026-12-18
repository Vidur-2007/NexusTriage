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
