/** Translated names for things the code knows by id: vitals, levels, form options and quick picks. */
import { useCallback } from 'react'
import type { LevelOrAbstain, VitalName } from '@/api/types'
import { levelKey } from '@/design/levels'
import en from './en.json'
import { useT, type MessageKey } from './index'

export function useLabels() {
  const t = useT()
  const vital = useCallback((name: VitalName) => t(`vital.${name}` as MessageKey), [t])
  const levelName = useCallback((level: LevelOrAbstain | string) => t(`level.${levelKey(level)}.name` as MessageKey), [t])
  const levelTarget = useCallback((level: LevelOrAbstain | string) => t(`level.${levelKey(level)}.target` as MessageKey), [t])
  /** "Level 2" or "nurse", as used inside a sentence. */
  const levelShort = useCallback((level: LevelOrAbstain) => (level === 'ABSTAIN' ? t('level.nurse') : t('level.n', { n: level })), [t])
  /** A form option's label (sex, pregnant, arrival); unknown values are shown as they are. */
  const option = useCallback((value: string) => {
    const key = `opt.${value}`
    return key in en ? t(key as MessageKey) : value
  }, [t])
  return { t, vital, levelName, levelTarget, levelShort, option }
}
