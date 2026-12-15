/** Motion system (Part D spec "Motion system"): durations, easings, springs, variants, motion levels. */
import type { Transition, Variants } from 'motion/react'

export const durations = { micro: 0.12, small: 0.2, medium: 0.35, story: 0.9 } as const
export const easeOutExpo = [0.22, 1, 0.36, 1] as const
export const springs = {
  ui: { type: 'spring', stiffness: 400, damping: 30 },
  story: { type: 'spring', stiffness: 120, damping: 20 },
} as const satisfies Record<string, Transition>

export type MotionLevel = 'full' | 'clinical' | 'reduced'

/** Work pages force at most `clinical`; reduced motion always wins. */
export function effectiveMotion(chosen: MotionLevel, page: 'story' | 'work', prefersReduced: boolean): MotionLevel {
  if (prefersReduced || chosen === 'reduced') return 'reduced'
  if (page === 'work') return 'clinical'
  return chosen
}

/** Duration capped by the motion level (clinical ≤ 200 ms, reduced = opacity only, near-instant). */
export function capDuration(seconds: number, level: MotionLevel): number {
  if (level === 'reduced') return Math.min(seconds, 0.12)
  if (level === 'clinical') return Math.min(seconds, durations.small)
  return seconds
}

export function fadeUp(level: MotionLevel, distance = 16): Variants {
  const y = level === 'reduced' ? 0 : distance
  return {
    hidden: { opacity: 0, y },
    show: { opacity: 1, y: 0, transition: { duration: capDuration(durations.medium, level), ease: easeOutExpo } },
  }
}

/** Page transition between app pages: cross-fade + 8 px slide. */
export function pageVariants(level: MotionLevel): Variants {
  const y = level === 'reduced' ? 0 : 8
  const duration = capDuration(durations.small, level)
  return {
    initial: { opacity: 0, y },
    animate: { opacity: 1, y: 0, transition: { duration, ease: easeOutExpo } },
    exit: { opacity: 0, y: -y, transition: { duration: duration * 0.75, ease: easeOutExpo } },
  }
}

export const stagger = (each = 0.06): Variants => ({ show: { transition: { staggerChildren: each } } })
