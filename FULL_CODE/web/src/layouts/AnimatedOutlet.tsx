import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { useLocation, useOutlet } from 'react-router'
import { pageVariants, type MotionLevel } from '@/design/motion'

/** Freezes the outgoing outlet so AnimatePresence can animate it out (cross-fade + 8 px slide). */
function Frozen() {
  const outlet = useOutlet()
  const [frozen] = useState(outlet)
  return frozen
}

export function AnimatedOutlet({ level }: { level: MotionLevel }) {
  const location = useLocation()
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div key={location.pathname} variants={pageVariants(level)} initial="initial" animate="animate" exit="exit">
        <Frozen />
      </motion.div>
    </AnimatePresence>
  )
}
