/**
 * F25/F26 on the mock API: a short excerpt of the primer, flags and departments (the real server reads
 * the full data pack), and a structure built from the mock's stored form with the same splitting rules
 * as nexus/features/l1/structure.py, without the text reader (no flags or negation). Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { ComplaintStructure, Glossary, PrimerSection } from '@/api/features/l1-reference'
import type { IntakeRecord } from '@/api/types'

const api = (path: string) => `*/api${path}`
const NOTE = '_Mock API: an excerpt. The real reference reads `FULL_CODE/data/triage_primer.md`._'

const PRIMER: PrimerSection[] = [
  { number: '2', title: 'The 5-level scale', markdown: `${NOTE}\n\n- Level 1: resuscitation\n- Level 2: emergency\n- Level 3: urgent\n- Level 4: less urgent\n- Level 5: non-urgent`, subsections: [] },
  {
    number: '3', title: 'The decision steps (apply in order and stop at the first that fits)',
    markdown: `${NOTE}\n\n### Step A: Level 1 if ANY of these apply\n\nSpO2 < 85, systolic BP < 80 (age ≥ 10), unresponsive.\n\n### Step B: Level 2 if ANY red flag (Section 4) OR ANY danger-zone vital sign\n\nSpO2 < 92, systolic ≤ 90, heart rate ≥ 131 (adult).\n\n### Step C: Level 3 if the patient needs ≥ 2 resources OR has ANY amber vital sign\n\nSpO2 92–93, temperature ≥ 39.1 °C.\n\n### Step D: otherwise Level 4 (one resource) or Level 5 (no resources)`,
    subsections: ['A', 'B', 'C', 'D'].map((l) => ({ anchor: `3${l}`, title: `Step ${l}` })),
  },
  { number: '4', title: 'Red-flag codes', markdown: `${NOTE}\n\nAny red flag means at least Level 2.`, subsections: [] },
]
const FLAGS = [
  { code: 'RF_CHEST_PAIN_CARDIAC', definition: 'Chest pain/pressure/heaviness that may be cardiac, or cardiac-equivalent symptoms in a diabetic/elderly patient' },
  { code: 'RF_DENGUE_WARNING', definition: 'Fever 2–7 days with a warning sign: abdominal pain, persistent vomiting, bleeding gums/nose, lethargy' },
  { code: 'RF_SNAKEBITE', definition: 'Any snakebite, or a bite by an unseen animal at night in the field' },
]
const DEPTS = [
  { department: 'Emergency/Casualty', typical_complaints: 'EVERY Level 1 or Level 2 patient, whatever the complaint' },
  { department: 'General Medicine', typical_complaints: 'fever, cold and cough, gastritis, loose motions, BP and diabetes problems' },
]
const GLOSSARY: Glossary = {
  needs_proofreading: ['hi', 'te'],
  entries: [
    { term: 'red flag', en: 'A sign that the patient may be seriously ill: at least Level 2', hi: 'गंभीर बीमारी का संकेत: कम से कम स्तर 2', te: 'తీవ్రమైన అనారోగ్య సూచన: కనీసం స్థాయి 2' },
    { term: 'ABSTAIN', en: 'Cannot assess from the form: send to a nurse now', hi: 'फ़ॉर्म से आकलन नहीं हो सकता: अभी नर्स के पास भेजें', te: 'ఫారం నుండి అంచనా వేయలేం: వెంటనే నర్సు దగ్గరకు పంపండి' },
  ],
}

const SPLIT = /\s*(?:[,.;।+&]|\b(?:and|aur|mariyu)\b)\s*/gi
const DURATION = /\b(?:\d+(?:\.\d+)?)\s*(?:din|days?|hafte|weeks?|mahine|months?|ghante|hours?|rojulu|roju)\b|\bsince\s+\w+\b|\b(?:kal|raat|subah)\s+se\b/i
const SEVERITY = ['bahut', 'tez', 'thoda', 'severe', 'very', 'chala']

export const handlers = [
  http.get(api('/reference/primer'), () => HttpResponse.json(PRIMER)),
  http.get(api('/reference/red-flags'), () => HttpResponse.json(FLAGS)),
  http.get(api('/reference/departments'), () => HttpResponse.json(DEPTS)),
  http.get(api('/reference/glossary'), () => HttpResponse.json(GLOSSARY)),
  http.get(api('/quality/:visitId/structure'), async ({ params }) => {
    const id = String(params.visitId)
    const res = await fetch(`/api/queue/${id}/record`)
    if (!res.ok) return HttpResponse.json({ detail: `${id} has no stored triage` }, { status: 404 })
    const text = ((await res.json()) as IntakeRecord).chief_complaint ?? ''
    const symptoms: ComplaintStructure['symptoms'] = []
    let start = 0
    for (const m of [...text.matchAll(SPLIT), null]) {
      const end = m ? m.index : text.length
      const piece = text.slice(start, end)
      const s = start + piece.length - piece.trimStart().length
      if (piece.trim()) symptoms.push({ phrase: piece.trim(), span: [s, s + piece.trim().length], flag: null, negated: false })
      if (m) start = m.index + m[0].length
    }
    const lower = text.toLowerCase()
    const body: ComplaintStructure = {
      visit_id: id, parts: symptoms.map((x) => x.phrase), symptoms, duration: DURATION.exec(text)?.[0] ?? null, fever_days: null,
      severity_words: SEVERITY.filter((w) => new RegExp(`\\b${w}\\b`).test(lower)), negated: [],
      departments: [{ department: 'General Medicine', probability: 0.82 }, { department: 'General Surgery', probability: 0.1 }, { department: 'Orthopaedics', probability: 0.04 }],
      possible_flags: [],
    }
    return HttpResponse.json(body)
  }),
]
