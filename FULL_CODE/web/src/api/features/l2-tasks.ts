/** F33 staff tasks and visit notes (L2): types and hooks for /api/tasks and /api/visits/{id}/notes. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '../client'

export type TaskType = 'recheck' | 'bring_report' | 'escort' | 'other'
export type StaffRole = 'nurse' | 'doctor'

export interface Task {
  id: number
  visit_id: string
  type: TaskType
  to_role: StaffRole
  from_role: string
  note: string
  status: 'open' | 'done'
  created_at: string
  due_at: string
  done_at: string | null
  done_by: string
  overdue: boolean
  due_soon: boolean
  minutes_left: number
}

export interface TaskSummary {
  open: number
  overdue: number
  due_soon: number
}

export interface VisitNote {
  id: number
  visit_id: string
  role: string
  text: string
  created_at: string
}

export const taskKeys = {
  all: ['l2', 'tasks'] as const,
  list: (role: StaffRole, status: 'open' | 'all') => ['l2', 'tasks', 'list', role, status] as const,
  summary: (role: StaffRole) => ['l2', 'tasks', 'summary', role] as const,
  notes: (visitId: string) => ['l2', 'notes', visitId] as const,
}

export const useTasks = (role: StaffRole, status: 'open' | 'all' = 'open') =>
  useQuery({ queryKey: taskKeys.list(role, status), queryFn: () => get<Task[]>(`/tasks?role=${role}&status=${status}`), refetchInterval: 30_000 })

export const useTaskSummary = (role: StaffRole) =>
  useQuery({ queryKey: taskKeys.summary(role), queryFn: () => get<TaskSummary>(`/tasks/summary?role=${role}`), refetchInterval: 30_000 })

export function useCreateTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { visit_id: string; type: TaskType; to_role: StaffRole; note: string; role: string; due_min?: number }) => post<Task>('/tasks', body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: taskKeys.all }),
  })
}

export function useTaskDone() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, role }: { id: number; role: string }) => post<Task>(`/tasks/${id}/done`, { role }),
    onSettled: () => void qc.invalidateQueries({ queryKey: taskKeys.all }),
  })
}

export const useVisitNotes = (visitId: string) =>
  useQuery({ queryKey: taskKeys.notes(visitId), queryFn: () => get<VisitNote[]>(`/visits/${encodeURIComponent(visitId)}/notes`), enabled: !!visitId })

export function useAddNote(visitId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ text, role }: { text: string; role: string }) => post<VisitNote>(`/visits/${encodeURIComponent(visitId)}/notes`, { text, role }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: taskKeys.notes(visitId) }),
  })
}

/** "in 12 min", "due now", "overdue 4 min" pieces for a task (the page words them). */
export function dueParts(t: Pick<Task, 'minutes_left' | 'overdue'>): { kind: 'overdue' | 'in'; min: number } {
  return t.overdue ? { kind: 'overdue', min: Math.max(1, Math.round(-t.minutes_left)) } : { kind: 'in', min: Math.max(0, Math.round(t.minutes_left)) }
}
