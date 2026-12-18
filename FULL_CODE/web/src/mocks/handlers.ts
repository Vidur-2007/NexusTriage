/**
 * MSW handlers for every endpoint in master spec Section 8, with a 40 ms fake latency.
 * Feature packs add `mocks/features/<feature>.ts` exporting `handlers`; they are spread after the core
 * handlers below (docs/specs/features/00-OVERALL-SPEC.md Section 4.2).
 */
import { delay, http, HttpResponse, ws, type RequestHandler, type WebSocketHandler } from 'msw'
import type {
  ActionRequest,
  AuditEntry,
  IntakeRecord,
  BatchResponse,
  LevelOrAbstain,
  QueueEvent,
  QueueItem,
  ReplayRequest,
  ReplayStatus,
  RulesTestRequest,
  TriageRequest,
  WhatIfRequest,
} from '@/api/types'
import { escalated, urgency } from '@/design/levels'
import { cleanVitals } from '@/lib/vitals'
import { mockTriage } from './engine'
import configJson from './fixtures/config.json'
import { demoCases } from './fixtures/demo'
import { auditEntry, localIso, pickLevel, queueItem, rng, seedQueue, simulateDay } from './fixtures/generate'
import healthJson from './fixtures/health.json'
import metricsJson from './fixtures/metrics.json'
import { LAB_MANIFEST } from './fixtures/labManifest'
import rulesJson from './fixtures/rules.json'
import rulesTestJson from './fixtures/rules_test.json'
import { SCAN_FIXTURE, SCAN_STATUS } from './fixtures/scan'
import { MODEL_CARD } from './modelCard'

const LATENCY = 40
const api = (path: string) => `*/api${path}`

/* ---------- in-memory server state ---------- */
const state = {
  queue: new Map<string, QueueItem>(seedQueue().map((i) => [i.visit_id, i])),
  audit: [] as AuditEntry[],
  replay: { status: 'idle', date: null, speed: null, n_total: 0, n_done: 0, queue_time: null, error: '' } as ReplayStatus,
  replayTimer: undefined as ReturnType<typeof setInterval> | undefined,
  /** Stored intake forms (GET /queue/:id/record), like the server's intake_records table. */
  records: new Map<string, IntakeRecord>(),
}

for (const item of state.queue.values())
  state.audit.push(auditEntry(state.audit.at(-1), { visit_id: item.visit_id, actor_role: 'system', action: 'triage', before_level: '', after_level: String(item.level), reason: 'seeded queue' }))

const queueLink = ws.link('*/api/queue/stream')

function publish(event: QueueEvent) {
  queueLink.broadcast(JSON.stringify(event))
}

function audit(e: Parameters<typeof auditEntry>[1]) {
  state.audit.push(auditEntry(state.audit.at(-1), e))
}

const LANE_RANK: Record<string, number> = { '1': 0, ABSTAIN: 1, '2': 2, '3': 3, '4': 4, '5': 5 }
function sortedQueue(): QueueItem[] {
  return [...state.queue.values()].sort(
    (a, b) => LANE_RANK[String(a.level)]! - LANE_RANK[String(b.level)]! || Number(b.overdue) - Number(a.overdue) || a.arrival_ts.localeCompare(b.arrival_ts),
  )
}

function upsert(item: QueueItem) {
  state.queue.set(item.visit_id, item)
  publish({ type: 'upsert', item })
}

/** Feature mocks publish their own `{ type: '<feature>.<verb>', … }` events on the queue stream. */
export function publishFeed(event: { type: string; [key: string]: unknown }) {
  queueLink.broadcast(JSON.stringify(event))
}

function stopReplay(status: ReplayStatus['status']) {
  if (state.replayTimer) clearInterval(state.replayTimer)
  state.replayTimer = undefined
  if (state.replay.status === 'running') state.replay = { ...state.replay, status }
}

const coreHandlers = [
  http.get(api('/intake-form/status'), async () => (await delay(LATENCY), HttpResponse.json(SCAN_STATUS))),
  http.post(api('/intake-form/scan'), async ({ request }) => {
    const file = (await request.formData()).get('file')
    await delay(600) // the real reader takes ~0.3 s plus upload
    if (!(file instanceof Blob) || file.size === 0) return HttpResponse.json({ detail: 'not a readable image (send a JPEG or PNG photo)' }, { status: 422 })
    return HttpResponse.json(SCAN_FIXTURE)
  }),
  http.get(api('/llm/status'), async () => (await delay(LATENCY), HttpResponse.json({ enabled: false, languages: [], voice: false }))),
  http.get(api('/health'), async () => (await delay(LATENCY), HttpResponse.json({ ...healthJson, versions: { ...healthJson.versions, models: 'mock-2026-12-16', stubs: '' }, models_loaded: true }))),

  http.post(api('/triage'), async ({ request }) => {
    const body = (await request.json()) as TriageRequest
    const result = mockTriage(body)
    await delay(LATENCY)
    // Re-triage of a queued visit keeps the more urgent of the new and the current level (as the server does).
    const current = state.queue.get(result.visit_id)
    const kept = current && urgency(current.level) < urgency(result.level) ? current.level : result.level
    const item = { ...queueItem(result.visit_id, kept, 0, new Date(), result.department, result.red_flags), triaged_level: result.level }
    upsert(item)
    const form: TriageRequest = { ...body }
    delete form.source
    state.records.set(result.visit_id, { ...form, visit_id: result.visit_id, arrival_ts: body.arrival_ts ?? localIso(new Date()) } as IntakeRecord)
    audit({ visit_id: result.visit_id, actor_role: 'system', action: 'triage', before_level: current ? String(current.level) : '', after_level: String(kept), reason: result.decision.reason })
    return HttpResponse.json(result)
  }),

  http.post(api('/whatif'), async ({ request }) => {
    const { record, changes } = (await request.json()) as WhatIfRequest
    await delay(LATENCY / 2)
    return HttpResponse.json(mockTriage({ ...record, ...changes } as TriageRequest))
  }),

  http.post(api('/triage/batch'), async ({ request }) => {
    const form = await request.formData()
    const file = form.get('file')
    if (!(file instanceof File)) return HttpResponse.json({ detail: 'no file' }, { status: 422 })
    const lines = (await file.text()).split(/\r?\n/).filter(Boolean)
    const n = Math.max(lines.length - 1, 0)
    const rand = rng(n)
    const levels: Record<string, number> = {}
    for (let i = 0; i < n; i++) {
      const l = String(pickLevel(rand()))
      levels[l] = (levels[l] ?? 0) + 1
    }
    await delay(400)
    const res: BatchResponse = {
      batch_id: 'mock-batch',
      rows: n,
      download_url: '/api/triage/batch/mock-batch.csv',
      summary: {
        n_uploaded: n,
        n_rejected: 0,
        levels,
        abstain_rate: n ? (levels.ABSTAIN ?? 0) / n : 0,
        n_emergency: (levels['1'] ?? 0) + (levels['2'] ?? 0),
        departments: { 'General Medicine': Math.round(n * 0.46), Paediatrics: Math.round(n * 0.14), 'Emergency/Casualty': Math.round(n * 0.05), Others: n - Math.round(n * 0.46) - Math.round(n * 0.14) - Math.round(n * 0.05) },
        red_flags: { RF_CHEST_PAIN_CARDIAC: Math.round(n * 0.006), RF_RESP_DISTRESS: Math.round(n * 0.004) },
        elapsed_ms: 12 + n * 0.3,
        rejected: [],
      },
    }
    return HttpResponse.json(res)
  }),
  http.get(api('/triage/batch/:id'), () =>
    new HttpResponse('visit_id,triage_level,department,red_flags\nOPD-MOCK0001,4,General Medicine,\n', { headers: { 'Content-Type': 'text/csv' } }),
  ),

  http.get(api('/rules'), async () => (await delay(LATENCY), HttpResponse.json(rulesJson))),
  http.post(api('/rules/test'), async ({ request }) => {
    const body = (await request.json()) as RulesTestRequest
    // The five Rules-page presets: answer with the real server's captured responses.
    const strip = (o: object) => JSON.stringify(Object.fromEntries(Object.entries(o).filter(([, v]) => v != null)))
    const captured = Object.values(rulesTestJson).find((c) => strip(c.request) === strip(body))
    if (captured) return (await delay(LATENCY), HttpResponse.json(captured.response))
    const result = mockTriage({ ...body, sex: body.pregnant === 'Y' ? 'F' : 'Other', arrival_mode: 'walk-in', chief_complaint: 'rules test' })
    await delay(LATENCY)
    return HttpResponse.json({ vitals: cleanVitals(body), floor: result.rule_floor })
  }),

  http.get(api('/metrics'), async () => (await delay(LATENCY), HttpResponse.json(metricsJson))),
  http.get(api('/models'), async () => (await delay(LATENCY), HttpResponse.json(LAB_MANIFEST))),
  http.get(api('/model-card'), async () => (await delay(LATENCY), new HttpResponse(MODEL_CARD, { headers: { 'Content-Type': 'text/markdown' } }))),
  http.get(api('/demo-cases'), async () => (await delay(LATENCY), HttpResponse.json(demoCases))),
  http.get(api('/config'), async () => (await delay(LATENCY), HttpResponse.json(configJson))),
  http.post(api('/config/reload'), async () => (await delay(LATENCY), HttpResponse.json({ previous_hash: configJson.config_hash, config_hash: configJson.config_hash, changed: false }))),

  http.get(api('/queue'), async () => (await delay(LATENCY), HttpResponse.json(sortedQueue()))),
  http.get(api('/queue/:visitId/record'), async ({ params }) => {
    await delay(LATENCY)
    const rec = state.records.get(String(params.visitId))
    return rec ? HttpResponse.json(rec) : HttpResponse.json({ detail: `${String(params.visitId)} has no stored intake form` }, { status: 404 })
  }),
  http.post(api('/queue/:visitId/action'), async ({ params, request }) => {
    const body = (await request.json()) as ActionRequest
    const item = state.queue.get(String(params.visitId))
    await delay(LATENCY)
    if (!item) return HttpResponse.json({ detail: `${String(params.visitId)} is not queued` }, { status: 404 })
    let after: LevelOrAbstain = item.level
    if (body.action === 'escalate') after = body.new_level ?? escalated(item.level)
    if (body.action === 'override') {
      if (!body.reason.trim()) return HttpResponse.json({ detail: 'an override needs a reason' }, { status: 422 })
      after = body.new_level ?? item.level
      if (urgency(after) > urgency(item.level) && body.role !== 'doctor')
        return HttpResponse.json({ detail: 'only a doctor can make a case less urgent' }, { status: 403 })
    }
    const status = { accept: 'accepted', escalate: 'escalated', override: 'overridden', remeasure: 'remeasure', call: 'called', seen: 'seen' }[body.action]
    const next: QueueItem = { ...item, level: after, status, lane: after === 'ABSTAIN' ? 'nurse_now' : 'main' }
    if (body.action === 'seen') {
      state.queue.delete(item.visit_id) // seen leaves the queue
      publish({ type: 'remove', item: next })
    } else upsert(next)
    audit({ visit_id: item.visit_id, actor_role: body.role, action: body.action, before_level: String(item.level), after_level: String(after), reason: body.reason })
    return HttpResponse.json(next)
  }),
  queueLink.addEventListener('connection', ({ client }) => {
    for (const item of sortedQueue()) client.send(JSON.stringify({ type: 'upsert', item } satisfies QueueEvent))
  }),

  http.post(api('/queue/replay'), async ({ request }) => {
    const req = (await request.json()) as ReplayRequest
    stopReplay('cancelled')
    if (req.clear !== false) {
      for (const item of state.queue.values()) publish({ type: 'remove', item })
      state.queue.clear()
    }
    const day = simulateDay(req.date)
    const events = day.nexus.timeline_sample
    const total = req.limit ? Math.min(req.limit, events.length) : events.length
    const start = new Date(`${req.date}T08:00:00`)
    // Start the clock at the first arrival so the demo never opens on an empty minute.
    let simMin = Math.max((events[0]?.arrival_min ?? 0) - 0.5, 0)
    state.replay = { status: 'running', date: req.date, speed: req.speed, n_total: total, n_done: 0, queue_time: localIso(new Date(start.getTime() + simMin * 60_000)), error: '' }
    const tickMs = 250
    state.replayTimer = setInterval(() => {
      simMin += (req.speed * tickMs) / 60_000
      const now = new Date(start.getTime() + simMin * 60_000)
      while (state.replay.n_done < total && events[state.replay.n_done]!.arrival_min <= simMin) {
        const e = events[state.replay.n_done]!
        upsert(queueItem(e.visit_id, e.level as LevelOrAbstain, simMin - e.arrival_min, now))
        state.replay.n_done += 1
      }
      for (const item of state.queue.values()) {
        const waited = (now.getTime() - new Date(item.arrival_ts).getTime()) / 60_000
        const fresh = queueItem(item.visit_id, item.level, Math.max(waited, 0), now, item.department, item.red_flags)
        const next = { ...item, waited_min: fresh.waited_min, overdue: fresh.overdue }
        // Broadcast once per whole minute (or overdue flip) so the lanes tick without flooding the socket.
        if (fresh.overdue !== item.overdue || Math.floor(fresh.waited_min) !== Math.floor(item.waited_min)) upsert(next)
        else state.queue.set(item.visit_id, next)
      }
      state.replay.queue_time = localIso(now)
      if (state.replay.n_done >= total) {
        stopReplay('done')
        state.replay = { ...state.replay, status: 'done' }
      }
    }, tickMs)
    await delay(LATENCY)
    return HttpResponse.json(state.replay)
  }),
  http.get(api('/queue/replay'), () => HttpResponse.json(state.replay)),
  http.delete(api('/queue/replay'), () => {
    stopReplay('cancelled')
    return HttpResponse.json(state.replay)
  }),

  http.get(api('/simulation'), async ({ request }) => {
    const date = new URL(request.url).searchParams.get('date') ?? '2026-08-25'
    await delay(120)
    return HttpResponse.json(simulateDay(date))
  }),

  http.get(api('/audit'), async ({ request }) => {
    const limit = Number(new URL(request.url).searchParams.get('limit') ?? 100)
    await delay(LATENCY)
    return HttpResponse.json({ n_entries: state.audit.length, chain_valid: true, entries: [...state.audit].reverse().slice(0, limit) })
  }),
  http.get(api('/queue/:visitId/slip'), ({ params }) =>
    new HttpResponse(`<!doctype html><title>Slip ${String(params.visitId)}</title><p>Mock slip for ${String(params.visitId)}</p>`, { headers: { 'Content-Type': 'text/html' } }),
  ),
]

type Handler = RequestHandler | WebSocketHandler
const featureModules = import.meta.glob<{ handlers?: Handler[] }>(['./features/*.ts', '!./features/*.test.ts'], { eager: true })

export const handlers: Handler[] = [...coreHandlers, ...Object.keys(featureModules).sort().flatMap((k) => featureModules[k]?.handlers ?? [])]
