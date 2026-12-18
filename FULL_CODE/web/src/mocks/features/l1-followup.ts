/**
 * F13 on the mock API: three questions from the real bank (config/features/followup.yaml), picked by words
 * in the mock's stored form. The preview re-triages through the mock /whatif and adds the flag the answer
 * targets (the mock engine reads vitals only, not the lexicon), so "Use updated triage" on mocks gets the
 * mock engine's level back; the real server's /triage raises the same flag as its preview. Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { Answers, FollowupPreview, FollowupQuestion } from '@/api/features/l1-followup'
import type { IntakeRecord, TriageResult } from '@/api/types'

const api = (path: string) => `*/api${path}`
const NONE = { id: 'none', none: true, append: null, set: {}, label: { en: 'None of these', hi: 'इनमें से कोई नहीं', te: 'వీటిలో ఏదీ లేదు' } }

type MockQuestion = FollowupQuestion & { words: RegExp; flags: Record<string, string> }

const BANK: MockQuestion[] = [
  {
    id: 'Q.CHEST', multi: true, words: /\b(chest|seen[ae]|chhati|gas|acidity|jalan|ghabrahat)\b/i,
    text: { en: 'With this chest or upper-belly discomfort, is there any of these?', hi: 'सीने या पेट के ऊपर की इस तकलीफ़ के साथ, क्या इनमें से कुछ है?', te: 'ఈ ఛాతీ లేదా పై పొట్ట ఇబ్బందితో పాటు, వీటిలో ఏదైనా ఉందా?' },
    options: [
      { id: 'sweating', none: false, append: 'chest pain with cold sweat', set: {}, label: { en: 'Cold sweat', hi: 'ठंडा पसीना', te: 'చల్లని చెమట' } },
      { id: 'arm_jaw', none: false, append: 'chest pain going to left arm', set: {}, label: { en: 'Pain spreads to the arm or jaw', hi: 'दर्द बाँह या जबड़े तक जाता है', te: 'నొప్పి చేయి లేదా దవడ వరకు వెళ్తుంది' } },
      NONE,
    ],
    flags: { sweating: 'RF_CHEST_PAIN_CARDIAC', arm_jaw: 'RF_CHEST_PAIN_CARDIAC' },
  },
  {
    id: 'Q.FEVER_SIGNS', multi: true, words: /\b(fever|bukhaa?r|jwaram|taap)\b/i,
    text: { en: 'With the fever, is there any of these?', hi: 'बुखार के साथ, क्या इनमें से कुछ है?', te: 'జ్వరంతో పాటు, వీటిలో ఏదైనా ఉందా?' },
    options: [
      { id: 'gums', none: false, append: 'bleeding gums', set: {}, label: { en: 'Bleeding from gums or nose', hi: 'मसूड़ों या नाक से खून', te: 'చిగుళ్ళు లేదా ముక్కు నుండి రక్తం' } },
      { id: 'rash', none: false, append: 'red spots on skin', set: {}, label: { en: 'Red spots or rash on the skin', hi: 'त्वचा पर लाल दाने', te: 'చర్మంపై ఎర్రని మచ్చలు' } },
      { id: 'vomiting', none: false, append: 'vomiting everything', set: {}, label: { en: 'Vomits everything, keeps nothing down', hi: 'जो भी खाए-पिए, उल्टी हो जाती है', te: 'ఏది తిన్నా తాగినా వాంతి అవుతుంది' } },
      NONE,
    ],
    flags: { gums: 'RF_DENGUE_WARNING', vomiting: 'RF_DENGUE_WARNING' },
  },
  {
    id: 'Q.BITE', multi: false, words: /\b(bite|bitten|kaa?t[aie]?|sting|dank)\b/i,
    text: { en: 'What bit or stung?', hi: 'किसने काटा या डंक मारा?', te: 'ఏది కుట్టింది లేదా కరిచింది?' },
    options: [
      { id: 'snake', none: false, append: 'snake bite', set: {}, label: { en: 'Snake', hi: 'साँप', te: 'పాము' } },
      { id: 'dog', none: false, append: 'dog bite', set: {}, label: { en: 'Dog', hi: 'कुत्ता', te: 'కుక్క' } },
      { ...NONE, id: 'unknown', label: { en: 'Not sure', hi: 'पता नहीं', te: 'తెలియదు' } },
    ],
    flags: { snake: 'RF_SNAKEBITE' },
  },
]

const strip = ({ words: _w, flags: _f, ...q }: MockQuestion): FollowupQuestion => q

async function stored(id: string): Promise<IntakeRecord | null> {
  const res = await fetch(`/api/queue/${encodeURIComponent(id)}/record`)
  return res.ok ? ((await res.json()) as IntakeRecord) : null
}

const whatif = async (record: IntakeRecord, changes: Partial<IntakeRecord> = {}) =>
  (await (await fetch('/api/whatif', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ record, changes }) })).json()) as TriageResult

const rank = (level: TriageResult['level']) => (level === 'ABSTAIN' ? 1.5 : level)
const missing = (id: string) => HttpResponse.json({ detail: `${id} has no stored triage and intake record` }, { status: 404 })

export const handlers = [
  http.post(api('/followup/questions'), async ({ request }) => {
    const { visit_id: id } = (await request.json()) as { visit_id: string }
    const rec = await stored(id)
    if (!rec) return missing(id)
    const before = await whatif(rec)
    const urgent = before.level === 'ABSTAIN' || before.level <= 2
    const questions = urgent ? [] : BANK.filter((q) => q.words.test(rec.chief_complaint ?? '')).slice(0, 3).map(strip)
    return HttpResponse.json({ visit_id: id, questions })
  }),

  http.post(api('/followup/preview'), async ({ request }) => {
    const { visit_id: id, answers } = (await request.json()) as { visit_id: string; answers: Answers }
    const rec = await stored(id)
    if (!rec) return missing(id)
    const phrases: string[] = []
    const flags: string[] = []
    for (const [qid, ticked] of Object.entries(answers)) {
      const q = BANK.find((b) => b.id === qid)
      if (!q) return HttpResponse.json({ detail: `unknown question(s): ${qid}` }, { status: 422 })
      for (const o of q.options.filter((x) => ticked.includes(x.id) && !x.none)) {
        if (o.append) phrases.push(o.append)
        const flag = q.flags[o.id]
        if (flag && !flags.includes(flag)) flags.push(flag)
      }
    }
    const complaint = [rec.chief_complaint?.trim().replace(/[ ,.;]+$/, ''), ...phrases].filter(Boolean).join(', ')
    const record = { ...rec, chief_complaint: complaint }
    const before = await whatif(rec)
    let after = await whatif(rec, { chief_complaint: complaint })
    if (flags.length && rank(after.level) > 2)
      after = { ...after, level: 2, department: 'Emergency/Casualty', red_flags: [...new Set([...after.red_flags, ...flags])] }
    const newFlags = after.red_flags.filter((f) => !before.red_flags.includes(f))
    const label = (l: TriageResult['level']) => (l === 'ABSTAIN' ? 'ABSTAIN' : `Level ${l}`)
    const changed = after.level !== before.level || newFlags.length > 0
    const preview: FollowupPreview = {
      visit_id: id, before, after, changed, new_flags: newFlags, kept_level: null, record,
      summary: changed ? `${label(before.level)} → ${label(after.level)}${newFlags.length ? `: ${newFlags.join(', ')}` : ''}` : `No change: ${label(before.level)}`,
    }
    return HttpResponse.json(preview)
  }),
]
