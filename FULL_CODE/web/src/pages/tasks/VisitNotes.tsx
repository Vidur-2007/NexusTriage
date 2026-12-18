/** F33: a visit's short note thread (console result card and doctor view), live via `notes.added`. */
import { useQueryClient } from '@tanstack/react-query'
import { MessageSquare } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { taskKeys, useAddNote, useVisitNotes } from '@/api/features/l2-tasks'
import { useFeed } from '@/api/feed'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export function VisitNotes({ visitId, role: fixedRole }: { visitId: string; role?: 'nurse' | 'doctor' }) {
  const t = useT()
  const uiRole = useUi((s) => s.role)
  const role = fixedRole ?? uiRole
  const qc = useQueryClient()
  const notes = useVisitNotes(visitId)
  const add = useAddNote(visitId)
  const [text, setText] = useState('')
  useFeed((e) => {
    if (e.visit_id === visitId) void qc.invalidateQueries({ queryKey: taskKeys.notes(visitId) })
  }, ['notes.*'])
  const list = notes.data ?? []
  return (
    <section aria-label={t('f.tasks.notesTitle')} data-testid="l2-visit-notes" className="space-y-2">
      <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
        <MessageSquare aria-hidden className="size-3.5" /> {t('f.tasks.notesTitle')}
      </h3>
      {list.length === 0 ? (
        <p className="text-sm text-muted">{t('f.tasks.notesEmpty')}</p>
      ) : (
        <ul className="space-y-1.5">
          {list.map((n) => (
            <li key={n.id} className="rounded-lg bg-surface/80 px-3 py-1.5 text-sm">
              <span className="tabular mr-2 text-xs text-muted">{n.created_at.slice(11, 16)} · {n.role === 'doctor' ? t('f.tasks.roleDoctor') : n.role === 'nurse' ? t('f.tasks.roleNurse') : n.role}</span>
              <span className="whitespace-pre-wrap">{n.text}</span>
            </li>
          ))}
        </ul>
      )}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (!text.trim()) return
          add.mutate({ text: text.trim(), role }, { onSuccess: () => setText(''), onError: () => toast.error(t('f.tasks.noteFailed')) })
        }}
      >
        <input aria-label={t('f.tasks.notePlaceholder')} value={text} maxLength={500} onChange={(e) => setText(e.target.value)} placeholder={t('f.tasks.notePlaceholder')} className="h-9 min-w-0 flex-1 rounded-lg border hairline bg-surface px-3 text-sm focus:border-accent focus:outline-none" />
        <button type="submit" disabled={!text.trim() || add.isPending} className="rounded-lg border hairline px-3 text-sm hover:bg-track disabled:opacity-50">{t('f.tasks.noteSend')}</button>
      </form>
    </section>
  )
}
