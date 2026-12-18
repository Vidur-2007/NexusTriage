/** F33 task inbox per role: overdue first, due soon, done (audited); a re-check task opens the console. */
import { useQueryClient } from '@tanstack/react-query'
import { ListTodo } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { dueParts, useTaskDone, useTasks, type StaffRole, type Task } from '@/api/features/l2-tasks'
import { useTokens } from '@/api/features/l2-tokens'
import { useFeed } from '@/api/feed'
import { Button } from '@/components/ui/button'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

function TaskRow({ task, token, role }: { task: Task; token?: number; role: StaffRole }) {
  const t = useT()
  const done = useTaskDone()
  const due = dueParts(task)
  const roleName = (r: string) => (r === 'doctor' ? t('f.tasks.roleDoctor') : r === 'nurse' ? t('f.tasks.roleNurse') : r)
  return (
    <li data-testid="l2-task" data-overdue={task.overdue || undefined} className={cn('flex flex-wrap items-center gap-3 rounded-xl border p-3', task.status === 'done' ? 'hairline opacity-60' : task.overdue ? 'border-l1/60 bg-l1/5' : task.due_soon ? 'border-l3/60 bg-l3/5' : 'hairline')}>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-semibold">{t(`f.tasks.type.${task.type}`)}</span>
          {token !== undefined && <span className="tabular rounded-md bg-track px-1.5 text-xs">#{token}</span>}
          <span className="tabular text-xs text-muted">{task.visit_id}</span>
          <span className="text-xs text-muted">{t('f.tasks.from', { role: roleName(task.from_role) })}</span>
        </p>
        {task.note && <p className="mt-0.5 text-sm text-muted">{task.note}</p>}
      </div>
      {task.status === 'done' ? (
        <span className="text-xs text-muted">{t('f.tasks.doneAt', { time: (task.done_at ?? '').slice(11, 16), role: roleName(task.done_by) })}</span>
      ) : (
        <>
          <span className={cn('tabular text-xs font-medium', task.overdue ? 'text-l1' : task.due_soon ? 'text-l3' : 'text-muted')}>
            {due.kind === 'overdue' ? t('f.tasks.overdue', { min: due.min }) : t('f.tasks.dueIn', { min: due.min })}
            {task.due_soon && ` · ${t('f.tasks.dueSoon')}`}
          </span>
          {task.type === 'recheck' && (
            <Link to={`/console?load=${encodeURIComponent(task.visit_id)}&recheck=1`} className="rounded-lg border border-l3/60 px-2 py-1 text-xs text-l3 hover:bg-l3/15">{t('f.tasks.openConsole')}</Link>
          )}
          <Button size="sm" onClick={() => done.mutate({ id: task.id, role }, { onSuccess: () => toast.success(t('f.tasks.doneToast')), onError: (e) => toast.error(e.message) })} disabled={done.isPending}>
            {t('f.tasks.done')}
          </Button>
        </>
      )}
    </li>
  )
}

export function TaskInbox() {
  const t = useT()
  const uiRole = useUi((s) => s.role)
  const [params, setParams] = useSearchParams()
  const role: StaffRole = params.get('role') === 'doctor' ? 'doctor' : params.get('role') === 'nurse' ? 'nurse' : uiRole
  const [showDone, setShowDone] = useState(false)
  const qc = useQueryClient()
  const tasks = useTasks(role, showDone ? 'all' : 'open')
  const tokens = useTokens()
  useFeed(() => void qc.invalidateQueries({ queryKey: ['l2', 'tasks'] }), ['tasks.*'])
  const tokenOf = new Map((tokens.data?.tokens ?? []).map((x) => [x.visit_id, x.token]))
  const list = tasks.data ?? []
  return (
    <div className="mx-auto max-w-4xl">
      <header className="mb-6 flex flex-wrap items-center gap-3">
        <h1 className="mr-auto flex items-center gap-2 font-display text-3xl font-semibold tracking-tight"><ListTodo aria-hidden className="size-7 text-accent" />{t('f.tasks.title')}</h1>
        <div role="radiogroup" aria-label={t('f.tasks.title')} className="flex rounded-lg border hairline p-1">
          {(['nurse', 'doctor'] as const).map((r) => (
            <button key={r} role="radio" aria-checked={role === r} onClick={() => setParams({ role: r }, { replace: true })} className={cn('rounded-md px-3 py-1.5 text-sm', role === r ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
              {r === 'nurse' ? t('f.tasks.nurses') : t('f.tasks.doctors')}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-muted">
          <input type="checkbox" checked={showDone} onChange={(e) => setShowDone(e.target.checked)} /> {t('f.tasks.showDone')}
        </label>
      </header>
      <p className="mb-4 text-sm text-muted">{t('f.tasks.subtitle')}</p>
      {tasks.isPending ? <div className="skeleton h-24" /> : list.length === 0 ? (
        <p className="py-10 text-center text-muted">{t('f.tasks.empty')}</p>
      ) : (
        <ul className="space-y-2">{list.map((task) => <TaskRow key={task.id} task={task} token={tokenOf.get(task.visit_id)} role={role} />)}</ul>
      )}
    </div>
  )
}
