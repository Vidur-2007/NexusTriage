/** MSW handlers for F33 (L2): tasks and visit notes in memory, due times on the wall clock. */
import { http, HttpResponse } from 'msw'
import type { Task, TaskSummary, VisitNote } from '@/api/features/l2-tasks'

const api = (path: string) => `*/api${path}`
const DUE: Record<string, number> = { recheck: 15, bring_report: 30, escort: 10, other: 30 }
const tasks: Task[] = []
const notes: VisitNote[] = []

function view(t: Task): Task {
  const left = (Date.parse(t.due_at) - Date.now()) / 60_000
  const open = t.status === 'open'
  return { ...t, minutes_left: Math.round(left * 10) / 10, overdue: open && left < 0, due_soon: open && left >= 0 && left <= 5 }
}

export const handlers = [
  http.get(api('/tasks/summary'), ({ request }) => {
    const role = new URL(request.url).searchParams.get('role')
    const open = tasks.filter((t) => t.status === 'open' && (!role || t.to_role === role)).map(view)
    const body: TaskSummary = { open: open.length, overdue: open.filter((t) => t.overdue).length, due_soon: open.filter((t) => t.due_soon).length }
    return HttpResponse.json(body)
  }),
  http.get(api('/tasks'), ({ request }) => {
    const q = new URL(request.url).searchParams
    const role = q.get('role')
    const all = q.get('status') === 'all'
    return HttpResponse.json(tasks.filter((t) => (!role || t.to_role === role) && (all || t.status === 'open')).map(view).sort((a, b) => Number(a.status !== 'open') - Number(b.status !== 'open') || a.due_at.localeCompare(b.due_at)))
  }),
  http.post(api('/tasks'), async ({ request }) => {
    const b = (await request.json()) as { visit_id: string; type: Task['type']; to_role: Task['to_role']; note?: string; role?: string; due_min?: number }
    const now = Date.now()
    const t: Task = {
      id: tasks.length + 1, visit_id: b.visit_id, type: b.type, to_role: b.to_role, from_role: b.role ?? 'doctor', note: b.note ?? '', status: 'open',
      created_at: new Date(now).toISOString(), due_at: new Date(now + (b.due_min ?? DUE[b.type] ?? 30) * 60_000).toISOString(),
      done_at: null, done_by: '', overdue: false, due_soon: false, minutes_left: 0,
    }
    tasks.push(t)
    return HttpResponse.json(view(t))
  }),
  http.post(api('/tasks/:id/done'), async ({ params, request }) => {
    const t = tasks.find((x) => x.id === Number(params.id))
    if (!t) return HttpResponse.json({ detail: 'no such task' }, { status: 404 })
    if (t.status !== 'open') return HttpResponse.json({ detail: 'already done' }, { status: 409 })
    const b = (await request.json().catch(() => ({}))) as { role?: string }
    Object.assign(t, { status: 'done', done_at: new Date().toISOString(), done_by: b.role ?? 'nurse' })
    return HttpResponse.json(view(t))
  }),
  http.get(api('/visits/:visitId/notes'), ({ params }) => HttpResponse.json(notes.filter((n) => n.visit_id === params.visitId))),
  http.post(api('/visits/:visitId/notes'), async ({ params, request }) => {
    const b = (await request.json()) as { text: string; role?: string }
    if (!b.text?.trim()) return HttpResponse.json({ detail: 'the note is empty' }, { status: 422 })
    const n: VisitNote = { id: notes.length + 1, visit_id: String(params.visitId), role: b.role ?? 'nurse', text: b.text.trim(), created_at: new Date().toISOString() }
    notes.push(n)
    return HttpResponse.json(n)
  }),
]
