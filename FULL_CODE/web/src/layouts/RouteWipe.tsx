import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router'
import { easeOutExpo } from '@/design/motion'

const isStory = (path: string) => path === '/'

/** Clip-path wipe in the brand gradient, only when crossing between the story page and the app. */
export function RouteWipe() {
  const { pathname } = useLocation()
  const prev = useRef(pathname)
  const [wipe, setWipe] = useState(0)
  const reduced = useReducedMotion()
  useEffect(() => {
    if (isStory(prev.current) !== isStory(pathname) && !reduced) setWipe((n) => n + 1)
    prev.current = pathname
  }, [pathname, reduced])
  return (
    <AnimatePresence>
      {wipe > 0 && (
        <motion.div
          key={wipe}
          aria-hidden
          className="pointer-events-none fixed inset-0 z-[100] bg-gradient-to-br from-accent via-violet to-bg"
          initial={{ clipPath: 'inset(0 100% 0 0)' }}
          animate={{ clipPath: ['inset(0 100% 0 0)', 'inset(0 0% 0 0)', 'inset(0 0 0 100%)'] }}
          transition={{ duration: 0.75, times: [0, 0.45, 1], ease: easeOutExpo }}
          onAnimationComplete={() => setWipe(0)}
        />
      )}
    </AnimatePresence>
  )
}
