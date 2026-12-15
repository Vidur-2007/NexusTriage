import { motion, useReducedMotion } from 'motion/react'
import { easeOutExpo } from '@/design/motion'

/** Headline split by words with a staggered rise, triggered when it scrolls into view. */
export function SplitWords({ text, className, delay = 0, as: Tag = 'h2' }: { text: string; className?: string; delay?: number; as?: 'h1' | 'h2' | 'p' }) {
  const reduced = useReducedMotion()
  const words = text.split(' ')
  const MotionTag = motion[Tag]
  return (
    <MotionTag className={className} initial="hidden" whileInView="show" viewport={{ once: true, margin: '-15% 0px' }} aria-label={text}>
      {words.map((w, i) => (
        <span key={i} aria-hidden className="inline-block overflow-hidden pb-[0.08em] align-bottom">
          <motion.span
            className="inline-block"
            variants={{
              hidden: reduced ? { opacity: 0 } : { y: '110%', opacity: 0 },
              show: { y: 0, opacity: 1, transition: { duration: reduced ? 0.12 : 0.8, ease: easeOutExpo, delay: delay + i * 0.045 } },
            }}
          >
            {w}
          </motion.span>
          {i < words.length - 1 && <span>&nbsp;</span>}
        </span>
      ))}
    </MotionTag>
  )
}
