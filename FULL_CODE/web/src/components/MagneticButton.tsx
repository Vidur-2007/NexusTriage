import { motion, useMotionValue, useReducedMotion, useSpring } from 'motion/react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { springs } from '@/design/motion'
import { cn } from '@/lib/cn'

interface Props {
  to?: string
  onClick?: () => void
  variant?: 'primary' | 'ghost'
  children: ReactNode
  className?: string
}

/** Story-page CTA that leans towards the pointer (spring), presses to 0.97. Plain link with reduced motion. */
export function MagneticButton({ to, onClick, variant = 'primary', children, className }: Props) {
  const reduced = useReducedMotion()
  const x = useMotionValue(0)
  const y = useMotionValue(0)
  const sx = useSpring(x, springs.story)
  const sy = useSpring(y, springs.story)
  const cls = cn(
    'relative inline-flex h-12 items-center gap-2 rounded-full px-6 font-medium',
    variant === 'primary' ? 'bg-accent text-bg shadow-[0_0_40px_-8px_var(--color-accent)]' : 'glass text-text',
    className,
  )
  const move = (e: React.PointerEvent<HTMLElement>) => {
    if (reduced || e.pointerType !== 'mouse') return
    const r = e.currentTarget.getBoundingClientRect()
    x.set((e.clientX - r.left - r.width / 2) * 0.3)
    y.set((e.clientY - r.top - r.height / 2) * 0.4)
  }
  const leave = () => {
    x.set(0)
    y.set(0)
  }
  const inner = <motion.span style={{ x: sx, y: sy }} className="inline-flex items-center gap-2">{children}</motion.span>
  return to ? (
    <motion.span whileTap={{ scale: 0.97 }} className="inline-block" onPointerMove={move} onPointerLeave={leave}>
      <Link to={to} className={cls}>{inner}</Link>
    </motion.span>
  ) : (
    <motion.button type="button" whileTap={{ scale: 0.97 }} onClick={onClick} onPointerMove={move} onPointerLeave={leave} className={cls}>
      {inner}
    </motion.button>
  )
}
