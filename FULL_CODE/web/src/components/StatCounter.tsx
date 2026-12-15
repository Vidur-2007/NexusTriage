import { useInView, useMotionValue, useMotionValueEvent, useReducedMotion, useSpring } from 'motion/react'
import { useEffect, useRef, useState } from 'react'

interface Props {
  value: number
  format?: (v: number) => string
  className?: string
}

/** Number that counts up (useSpring) when it scrolls into view; instant with reduced motion. */
export function StatCounter({ value, format = (v) => Math.round(v).toLocaleString(), className }: Props) {
  const ref = useRef<HTMLSpanElement>(null)
  const inView = useInView(ref, { once: true })
  const reduced = useReducedMotion()
  const mv = useMotionValue(0)
  const spring = useSpring(mv, { stiffness: 60, damping: 18 })
  const [text, setText] = useState(format(0))
  useMotionValueEvent(spring, 'change', (v) => setText(format(v)))
  useEffect(() => {
    if (!reduced && inView) mv.set(value)
  }, [inView, value, reduced, mv])
  return (
    <span ref={ref} className={className}>
      <span aria-hidden>{reduced ? format(value) : text}</span>
      <span className="sr-only">{format(value)}</span>
    </span>
  )
}
