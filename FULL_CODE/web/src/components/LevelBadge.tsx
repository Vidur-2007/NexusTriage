import { motion } from 'motion/react'
import type { LevelOrAbstain } from '@/api/types'
import { levelMeta } from '@/design/levels'
import { springs } from '@/design/motion'
import { useLabels } from '@/i18n/labels'
import { cn } from '@/lib/cn'

interface Props {
  level: LevelOrAbstain
  size?: 'lg' | 'md' | 'sm'
  /** Shared-element id so the badge can travel from the console into the queue. */
  layoutId?: string
  className?: string
}

/** Triage level: colour + icon + number + name + target time; never colour alone. */
export function LevelBadge({ level, size = 'md', layoutId, className }: Props) {
  const { t, levelName, levelTarget } = useLabels()
  const meta = levelMeta(level)
  const Icon = meta.icon
  const abstain = level === 'ABSTAIN'
  const name = levelName(level)
  const target = levelTarget(level)
  const label = abstain ? name : `${t('level.n', { n: level })}, ${name}, ${target.toLowerCase()}`
  if (size === 'sm') {
    return (
      <motion.span
        layoutId={layoutId}
        data-level={meta.key}
        aria-label={label}
        className={cn('tabular inline-flex h-6 items-center gap-1 rounded-full px-2 text-xs font-semibold', className)}
        style={{ color: meta.color, backgroundColor: `color-mix(in oklab, ${meta.color} 16%, transparent)` }}
      >
        <Icon aria-hidden className="size-3.5" />
        {abstain ? t('role.nurse') : `L${level}`}
      </motion.span>
    )
  }
  const lg = size === 'lg'
  return (
    <motion.div
      layoutId={layoutId}
      layout
      data-level={meta.key}
      role="img"
      aria-label={label}
      initial={{ scale: 0.92, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={springs.ui}
      className={cn('inline-flex items-center gap-4 rounded-[14px] border', lg ? 'p-4 pr-6' : 'p-3 pr-4', className)}
      style={{
        borderColor: `color-mix(in oklab, ${meta.color} 45%, transparent)`,
        backgroundColor: `color-mix(in oklab, ${meta.color} 10%, transparent)`,
        boxShadow: lg ? `0 0 48px -12px ${meta.color}` : undefined,
      }}
    >
      <span
        className={cn('tabular grid place-items-center rounded-xl font-display font-bold text-bg', lg ? 'size-16 text-4xl' : 'size-11 text-2xl')}
        style={{ backgroundColor: meta.color }}
      >
        {abstain ? <Icon aria-hidden className={lg ? 'size-8' : 'size-6'} /> : level}
      </span>
      <span className="flex flex-col">
        <span className={cn('flex items-center gap-2 font-display font-semibold', lg ? 'text-2xl' : 'text-lg')} style={{ color: meta.color }}>
          {!abstain && <Icon aria-hidden className="size-5" />}
          {abstain ? name : `${t('level.n', { n: level })} · ${name}`}
        </span>
        <span className="text-sm text-muted">{t('level.target', { target })}</span>
      </span>
    </motion.div>
  )
}
