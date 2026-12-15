import { useReducedMotion } from 'motion/react'
import { effectiveMotion, type MotionLevel } from '@/design/motion'
import { useUi } from '@/store/ui'

/** The motion level a page may use: work pages are capped at `clinical`; reduced motion always wins. */
export function useMotionLevel(page: 'story' | 'work'): MotionLevel {
  const chosen = useUi((s) => s.motion)
  const prefersReduced = useReducedMotion() ?? false
  return effectiveMotion(chosen, page, prefersReduced)
}
