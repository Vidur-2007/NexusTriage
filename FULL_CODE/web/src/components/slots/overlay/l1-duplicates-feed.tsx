/**
 * F22: one listener for the whole app. A `duplicates.*` feed event refreshes the open suspicions, so every
 * queue-row badge updates without each row opening its own subscription. Renders nothing. Owner: L1.
 */
import { useQueryClient } from '@tanstack/react-query'
import { useFeed } from '@/api/feed'
import { duplicateKeys } from '@/api/features/l1-duplicates'

export const order = 80

const TYPES = ['duplicates.*'] as const

export default function DuplicatesFeed() {
  const qc = useQueryClient()
  useFeed(() => void qc.invalidateQueries({ queryKey: duplicateKeys.all }), TYPES)
  return null
}
