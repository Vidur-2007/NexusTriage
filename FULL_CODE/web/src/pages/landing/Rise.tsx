import { motion, useInView } from 'motion/react'
import { useRef } from 'react'
import { cn } from '@/lib/cn'
import { useMotionLevel } from '@/lib/useMotionLevel'

interface Props {
  as?: 'h1' | 'h2' | 'h3' | 'p'
  id?: string
  className?: string
  center?: boolean
  children: string
}

const letterSpring = { type: 'spring', stiffness: 220, damping: 22 } as const

/** Heading whose letters rise into place, 30 ms apart, the first time it scrolls into view. */
export function Rise({ as = 'h2', id, className, center, children }: Props) {
  const level = useMotionLevel('story')
  const ref = useRef<HTMLHeadingElement>(null)
  const Tag = as as 'h2'
  const inView = useInView(ref, { once: true })

  if (level === 'reduced')
    return (
      <Tag id={id} className={className}>
        {children}
      </Tag>
    )

  let index = 0
  const words = children.split(/\s+/).filter(Boolean)
  return (
    <Tag ref={ref} id={id} aria-label={children} className={cn('relative flex flex-wrap gap-x-[0.3em]', center && 'justify-center', className)}>
      {words.map((word, w) => (
        <span key={w} aria-hidden className="inline-block overflow-hidden">
          {Array.from(word).map((ch, c) => {
            const delay = index++ * 0.03
            return (
              <motion.span
                key={c}
                className="inline-block"
                initial={{ opacity: 0, y: 24 }}
                animate={inView ? { opacity: 1, y: 0 } : { opacity: 0, y: 24 }}
                transition={{ ...letterSpring, delay }}
              >
                {ch}
              </motion.span>
            )
          })}
        </span>
      ))}
    </Tag>
  )
}
