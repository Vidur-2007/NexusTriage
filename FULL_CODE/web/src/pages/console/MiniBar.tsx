import { ChevronDown } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import type { LevelOrAbstain } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { useT } from '@/i18n'

/** Below 1024 px: a bar above the bottom tabs with the level while the result card is off screen. */
export function MiniBar({ level, targetId }: { level: LevelOrAbstain | null; targetId: string }) {
  const t = useT()
  const [offscreen, setOffscreen] = useState(false)
  useEffect(() => {
    const el = document.getElementById(targetId)
    if (!el) return
    const io = new IntersectionObserver(([e]) => setOffscreen(!(e?.isIntersecting ?? true)), { threshold: 0.15 })
    io.observe(el)
    return () => io.disconnect()
  }, [targetId])
  const show = level != null && offscreen
  return (
    <AnimatePresence>
      {show && (
        <motion.button
          type="button"
          initial={{ y: 24, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: 24, opacity: 0 }}
          onClick={() => document.getElementById(targetId)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
          className="no-print glass fixed inset-x-3 bottom-[68px] z-30 flex items-center gap-3 rounded-[14px] border hairline px-3 py-2 shadow-lg lg:hidden"
        >
          <LevelBadge level={level} size="sm" />
          <span className="ml-auto flex items-center gap-1 text-sm">{t('console.viewResult')} <ChevronDown aria-hidden className="size-4" /></span>
        </motion.button>
      )}
    </AnimatePresence>
  )
}
