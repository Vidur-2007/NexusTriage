/** F33 (L2): "3 overdue tasks" for the current role on every app page, linking to the inbox. */
import { useQueryClient } from '@tanstack/react-query'
import { ListTodo } from 'lucide-react'
import { Link } from 'react-router'
import { useTaskSummary } from '@/api/features/l2-tasks'
import { useFeed } from '@/api/feed'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 45

export default function L2TasksCounter() {
  const t = useT()
  const role = useUi((s) => s.role)
  const qc = useQueryClient()
  const { data } = useTaskSummary(role)
  useFeed(() => void qc.invalidateQueries({ queryKey: ['l2', 'tasks'] }), ['tasks.*'])
  const n = data?.overdue ?? 0
  if (n === 0) return null
  return (
    <Link
      to={`/tasks?role=${role}`}
      data-testid="l2-tasks-counter"
      className="fixed bottom-14 left-4 z-40 inline-flex items-center gap-2 rounded-full border border-l2/60 bg-surface px-3 py-1.5 text-sm font-medium text-l2 shadow-lg hover:bg-l2/15"
    >
      <ListTodo aria-hidden className="size-4" />
      {t('f.tasks.counter', { n })}
    </Link>
  )
}
