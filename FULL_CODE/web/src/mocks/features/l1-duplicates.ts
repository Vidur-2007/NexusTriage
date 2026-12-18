/**
 * F22 on the mock API: suspicions are worked out on each GET from the mock queue and its stored forms
 * (the real server checks each console triage as it happens), with the same checks as
 * config/features/duplicates.yaml and a simple similarity in place of difflib. "Same patient" marks the
 * less urgent visit seen through the mock queue action. Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { Duplicate, DuplicateDecision } from '@/api/features/l1-duplicates'
import type { IntakeRecord, QueueItem } from '@/api/types'

const api = (path: string) => `*/api${path}`
const CFG = { window_min: 120, age_tolerance: 1, min_text_similarity: 0.75, min_complaint_chars: 6 }

const normalise = (s: string | null | undefined) => (s ?? '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}\p{M}\s]/gu, ' ').split(/\s+/).filter(Boolean).join(' ')

/** 2 × longest common subsequence / total length: close to difflib's ratio for short texts. */
function ratio(a: string, b: string): number {
  if (!a || !b) return 0
  let prev = new Array<number>(b.length + 1).fill(0)
  for (const ca of a) {
    const cur = [0]
    for (let j = 1; j <= b.length; j++) cur[j] = ca === b[j - 1] ? prev[j - 1]! + 1 : Math.max(prev[j]!, cur[j - 1]!)
    prev = cur
  }
  return (2 * prev[b.length]!) / (a.length + b.length)
}

const age = (r: IntakeRecord) => (r.age_months != null ? r.age_months / 12 : r.age_years)
const decided = new Map<string, { status: DuplicateDecision; kept: string | null; role: string; at: string }>()
const ids = new Map<string, number>()
const idFor = (key: string) => ids.get(key) ?? ids.set(key, ids.size + 1).get(key)!

async function json<T>(path: string, init?: RequestInit): Promise<T | null> {
  const res = await fetch(path, init)
  return res.ok ? ((await res.json()) as T) : null
}

async function all(): Promise<Duplicate[]> {
  const queue = (await json<QueueItem[]>('/api/queue')) ?? []
  const forms = (await Promise.all(queue.map((q) => json<IntakeRecord>(`/api/queue/${q.visit_id}/record`)))).filter((r): r is IntakeRecord => r != null)
  forms.sort((x, y) => x.arrival_ts.localeCompare(y.arrival_ts))
  const out: Duplicate[] = []
  forms.forEach((later, i) => {
    for (const earlier of forms.slice(0, i)) {
      const minutes = Math.abs(Date.parse(later.arrival_ts) - Date.parse(earlier.arrival_ts)) / 60_000
      const [a, b] = [normalise(later.chief_complaint), normalise(earlier.chief_complaint)]
      if (later.arrival_ts.slice(0, 10) !== earlier.arrival_ts.slice(0, 10) || minutes > CFG.window_min) continue
      if (later.sex !== earlier.sex || Math.abs(age(later) - age(earlier)) > CFG.age_tolerance) continue
      if (Math.min(a.length, b.length) < CFG.min_complaint_chars) continue
      const score = Math.round(ratio(a, b) * 1000) / 1000
      if (score < CFG.min_text_similarity) continue
      const key = `${later.visit_id}|${earlier.visit_id}`
      const d = decided.get(key)
      out.push({
        id: idFor(key), visit_id: later.visit_id, other_id: earlier.visit_id, score, minutes_apart: Math.round(minutes * 10) / 10,
        reasons: [`same sex (${later.sex})`, `age ${age(earlier)} and ${age(later)}`, `complaint similarity ${score.toFixed(2)}`, `arrived ${Math.round(minutes)} min apart`],
        status: d?.status ?? 'open', created_at: later.arrival_ts, decided_at: d?.at ?? null, decided_role: d?.role ?? '', kept: d?.kept ?? null, heuristic: true,
      })
    }
  })
  return out.reverse()
}

const RANK = (l: QueueItem['level']) => (l === 'ABSTAIN' ? 1.5 : l)

export const handlers = [
  http.get(api('/duplicates'), async ({ request }) => {
    const status = new URL(request.url).searchParams.get('status')
    const list = await all()
    return HttpResponse.json(status ? list.filter((d) => d.status === status) : list)
  }),

  http.post(api('/duplicates/:id'), async ({ params, request }) => {
    const { decision, role = 'nurse' } = (await request.json()) as { decision: DuplicateDecision; role?: string }
    const dup = (await all()).find((d) => d.id === Number(params.id))
    if (!dup) return HttpResponse.json({ detail: `no duplicate suspicion ${String(params.id)}` }, { status: 404 })
    if (dup.status !== 'open') return HttpResponse.json({ detail: `already decided (${dup.status})` }, { status: 409 })
    let kept: string | null = null
    if (decision === 'same_patient') {
      const queue = (await json<QueueItem[]>('/api/queue')) ?? []
      const [later, earlier] = [queue.find((q) => q.visit_id === dup.visit_id), queue.find((q) => q.visit_id === dup.other_id)]
      kept = later && earlier && RANK(later.level) < RANK(earlier.level) ? dup.visit_id : dup.other_id
      const drop = kept === dup.visit_id ? dup.other_id : dup.visit_id
      await fetch(`/api/queue/${drop}/action`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ action: 'seen', reason: `duplicate of ${kept}`, role }) })
    }
    const at = new Date().toISOString()
    decided.set(`${dup.visit_id}|${dup.other_id}`, { status: decision, kept, role, at })
    return HttpResponse.json({ ...dup, status: decision, kept, decided_role: role, decided_at: at })
  }),
]
