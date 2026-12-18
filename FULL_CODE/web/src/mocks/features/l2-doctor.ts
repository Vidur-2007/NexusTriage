/** MSW handlers for F17 (L2): the doctor view reads the mock consults kept by the tokens mock. */
import { delay, http, HttpResponse } from 'msw'
import type { ConsultEntry, ConsultNote, DoctorCurrentResponse, DoctorTodayResponse, VitalLine } from '@/api/features/l2-doctor'
import type { IntakeRecord } from '@/api/types'
import { consults, mockQueue } from './l2-queue'

const api = (path: string) => `*/api${path}`
const ROSTER: Record<string, string> = { 'Room 1': 'Doctor A', 'Room 2': 'Doctor B' }
const notes = new Map<string, ConsultNote[]>()
const VITALS = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct'] as const

async function intake(url: string, visitId: string): Promise<IntakeRecord | null> {
  const res = await fetch(new URL(`/api/queue/${encodeURIComponent(visitId)}/record`, url))
  return res.ok ? ((await res.json()) as IntakeRecord) : null
}

function vitals(rec: IntakeRecord | null): VitalLine[] {
  if (!rec) return []
  return VITALS.map((name) => {
    const value = rec[name] ?? null
    return { name, value, state: value == null ? 'missing' : 'ok', note: '' }
  })
}

function unknownRoom(room: string) {
  return ROSTER[room] === undefined ? HttpResponse.json({ detail: `unknown room ${room}` }, { status: 422 }) : null
}

export const handlers = [
  http.get(api('/doctor/:room/current'), async ({ params, request }) => {
    const room = String(params.room)
    const bad = unknownRoom(room)
    if (bad) return bad
    const queue = await mockQueue(request.url)
    const open = consults.filter((c) => c.room === room && c.seen_wall === null).at(-1)
    const item = open && queue.find((i) => i.visit_id === open.visit_id)
    let patient: DoctorCurrentResponse['patient'] = null
    if (open && item) {
      const rec = await intake(request.url, item.visit_id)
      patient = {
        item, token: open.token, called_at: open.called_wall, called_wall: open.called_wall,
        complaint: rec?.chief_complaint ?? '', age: rec?.age_years ?? null, sex: rec?.sex ?? '',
        reasons: [`Mock: Level ${String(item.level)} from the mock queue`, ...item.red_flags.map((f) => `Red flag ${f}`)],
        rule_hits: [], vitals: vitals(rec), notes: notes.get(item.visit_id) ?? [],
      }
    }
    const body: DoctorCurrentResponse = { room, doctor: ROSTER[room] ?? '', patient }
    return (await delay(40), HttpResponse.json(body))
  }),
  http.get(api('/doctor/:room/today'), async ({ params, request }) => {
    const room = String(params.room)
    const bad = unknownRoom(room)
    if (bad) return bad
    const levels = new Map((await mockQueue(request.url)).map((i) => [i.visit_id, String(i.level)]))
    const rows: ConsultEntry[] = consults
      .filter((c) => c.room === room)
      .map((c) => ({ ...c, level: levels.get(c.visit_id) ?? '', status: c.seen_wall ? 'done' : 'open' }) satisfies ConsultEntry)
      .reverse()
    const done = rows.map((r) => r.minutes).filter((m): m is number => m != null).sort((a, b) => a - b)
    const median = done.length ? (done.length % 2 ? done[(done.length - 1) / 2]! : (done[done.length / 2 - 1]! + done[done.length / 2]!) / 2) : null
    const body: DoctorTodayResponse = { room, doctor: ROSTER[room] ?? '', consults: rows, median_minutes: median }
    return HttpResponse.json(body)
  }),
  http.post(api('/doctor/:visitId/note'), async ({ params, request }) => {
    const visitId = String(params.visitId)
    const { text = '' } = (await request.json()) as { text?: string }
    if (!text.trim()) return HttpResponse.json({ detail: 'the note is empty' }, { status: 422 })
    const note: ConsultNote = { id: Date.now(), created_at: new Date().toISOString(), role: 'doctor', text: text.trim() }
    notes.set(visitId, [...(notes.get(visitId) ?? []), note])
    return HttpResponse.json(note)
  }),
]
