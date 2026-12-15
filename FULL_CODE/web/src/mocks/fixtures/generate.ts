/** Deterministic generated mocks: simulation, queue, audit (shapes from backend schemas). */
import type { AuditEntry, LevelOrAbstain, QueueItem, SimResult, SimulationResponse, TimelineEvent } from '@/api/types'

/** Small seeded PRNG so mocks are stable between reloads and tests. */
export function rng(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s + 0x6d2b79f5) >>> 0
    let t = s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Training label mix (Part D spec "3D"): L1 0.4%, L2 3.6%, L3 18.5%, L4 45.1%, L5 32.5%; ~13% ABSTAIN under policy. */
export const LEVEL_MIX: Array<[LevelOrAbstain, number]> = [
  [1, 0.004],
  [2, 0.036],
  ['ABSTAIN', 0.13],
  [3, 0.161],
  [4, 0.392],
  [5, 0.277],
]

export function pickLevel(r: number): LevelOrAbstain {
  let acc = 0
  for (const [level, p] of LEVEL_MIX) {
    acc += p
    if (r < acc) return level
  }
  return 5
}

function percentile(xs: number[], q: number): number {
  if (!xs.length) return 0
  const s = [...xs].sort((a, b) => a - b)
  return s[Math.min(s.length - 1, Math.floor(q * (s.length - 1)))]!
}

const rank = (l: LevelOrAbstain | string) => (l === 'ABSTAIN' ? 1.5 : Number(l))

/** Two-doctor OPD day, FCFS vs priority by level (C's simulator, approximated for the mock). */
export function simulateDay(date: string, n = 220): SimulationResponse {
  const rand = rng(date.split('-').reduce((a, b) => a * 31 + Number(b), 7))
  const patients = Array.from({ length: n }, (_, i) => ({
    visit_id: `OPD-${(i * 7919 + 104729).toString(36).toUpperCase().padStart(8, '0').slice(-8)}`,
    arrival_min: Math.round((i / n) * 300 + rand() * 20),
    consult: 2 + Math.round(rand() * 4),
    level: pickLevel(rand()),
  })).sort((a, b) => a.arrival_min - b.arrival_min)

  const run = (policy: 'fcfs' | 'nexus'): SimResult => {
    const doctors = [0, 0]
    const waiting: typeof patients = []
    const done: TimelineEvent[] = []
    let i = 0
    let t = 0
    while (done.length < patients.length) {
      while (i < patients.length && patients[i]!.arrival_min <= t) waiting.push(patients[i++]!)
      const free = doctors.findIndex((d) => d <= t)
      if (free >= 0 && waiting.length) {
        if (policy === 'nexus') waiting.sort((a, b) => rank(a.level) - rank(b.level) || a.arrival_min - b.arrival_min)
        const p = waiting.shift()!
        doctors[free] = t + p.consult
        done.push({ visit_id: p.visit_id, arrival_min: p.arrival_min, start_min: t, level: p.level })
        continue
      }
      t += 1
    }
    const wait = (e: TimelineEvent) => e.start_min - e.arrival_min
    const em = done.filter((e) => e.level === 1 || e.level === 2)
    const byLevel: Record<string, number> = {}
    for (const l of ['1', '2', '3', '4', '5', 'ABSTAIN']) {
      const ws = done.filter((e) => String(e.level) === l).map(wait)
      if (ws.length) byLevel[l] = Math.round(percentile(ws, 0.5) * 10) / 10
    }
    return {
      policy,
      n_patients: done.length,
      emergency_wait_median_min: percentile(em.map(wait), 0.5),
      emergency_wait_p90_min: percentile(em.map(wait), 0.9),
      all_wait_p90_min: percentile(done.map(wait), 0.9),
      wait_by_level_median_min: byLevel,
      timeline_sample: done.slice(0, 160).sort((a, b) => a.arrival_min - b.arrival_min),
    }
  }
  return { date, fcfs: run('fcfs'), nexus: run('nexus') }
}

const DEPTS = ['General Medicine', 'Paediatrics', 'Orthopaedics', 'ENT', 'Ophthalmology', 'Dermatology', 'OBG', 'Dental', 'Surgery']
const FLAGS = ['RF_CHEST_PAIN_CARDIAC', 'RF_SNAKEBITE', 'RF_RESP_DISTRESS', 'RF_STROKE_SIGNS', 'RF_ANAPHYLAXIS']
const TARGET: Record<string, number | null> = { '1': 1, ABSTAIN: 5, '2': 15, '3': 60, '4': 120, '5': null }

/** Wall-clock ISO without a zone (like the backend's naive timestamps); parses back as local time. */
export const localIso = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 19)

export function queueItem(visit_id: string, level: LevelOrAbstain, waited: number, now: Date, dept?: string, flags: string[] = []): QueueItem {
  const target = TARGET[String(level)] ?? null
  return {
    visit_id,
    level,
    triaged_level: level,
    department: dept ?? (level === 1 || level === 2 ? 'Emergency/Casualty' : level === 'ABSTAIN' ? '' : DEPTS[visit_id.charCodeAt(5) % DEPTS.length]!),
    red_flags: flags,
    arrival_ts: localIso(new Date(now.getTime() - waited * 60_000)),
    waited_min: Math.round(waited * 10) / 10,
    status: 'waiting',
    overdue: target !== null && waited > target,
    lane: level === 'ABSTAIN' ? 'nurse_now' : 'main',
  }
}

export function seedQueue(now = new Date()): QueueItem[] {
  const rand = rng(42)
  return Array.from({ length: 18 }, (_, i) => {
    const level = i === 0 ? 2 : i === 1 ? 'ABSTAIN' : pickLevel(rand())
    const flags = level === 1 || level === 2 ? [FLAGS[Math.floor(rand() * FLAGS.length)]!] : []
    return queueItem(`OPD-Q${(1000 + i * 37).toString(36).toUpperCase().padStart(7, '0')}`, level, rand() * 140, now, undefined, flags)
  })
}

/** Fake-but-chained hashes so the audit page renders like the real SHA-256 chain. */
export function fakeHash(input: string): string {
  let h1 = 0x811c9dc5
  let h2 = 0x01000193
  for (let i = 0; i < input.length; i++) {
    h1 = Math.imul(h1 ^ input.charCodeAt(i), 16777619)
    h2 = Math.imul(h2 ^ input.charCodeAt(i), 2246822519)
  }
  const hex = (n: number) => (n >>> 0).toString(16).padStart(8, '0')
  return (hex(h1) + hex(h2)).repeat(4)
}

export function auditEntry(prev: AuditEntry | undefined, e: Omit<AuditEntry, 'id' | 'prev_hash' | 'hash' | 'ts' | 'config_hash' | 'manifest_version'>): AuditEntry {
  const prev_hash = prev?.hash ?? '0'.repeat(64)
  const base = { ...e, id: (prev?.id ?? 0) + 1, ts: localIso(new Date()), config_hash: '3be6dc2837fa', manifest_version: 'mock-2026-12-16', prev_hash }
  return { ...base, hash: fakeHash(prev_hash + JSON.stringify(base)) }
}
