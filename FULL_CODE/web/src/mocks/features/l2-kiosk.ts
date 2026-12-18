/** MSW handlers for F16 (L2): kiosk options (copied from intake_form.yaml + kiosk.yaml), drafts in memory. */
import { delay, http, HttpResponse, ws } from 'msw'
import type { DraftIn, KioskDraft, KioskOptions, ProblemOption, Receipt } from '@/api/features/l2-kiosk'

const api = (path: string) => `*/api${path}`
const feed = ws.link('*/api/queue/stream')

/** config/intake_form.yaml ticks.problems (phrase = what the complaint gets) with kiosk.yaml urgent_items. */
const PROBLEMS: (ProblemOption & { phrase: string })[] = [
  {"key": "chest_pain", "label": {"en": "Chest pain", "te": "ఛాతీ నొప్పి", "hi": "सीने में दर्द"}, "urgent": true, "phrase": "chest pain"},
  {"key": "breathing", "label": {"en": "Breathing trouble", "te": "ఊపిరి ఆడటం లేదు", "hi": "साँस की तकलीफ़"}, "urgent": true, "phrase": "struggling to breathe"},
  {"key": "fever", "label": {"en": "Fever", "te": "జ్వరం", "hi": "बुखार"}, "urgent": false, "phrase": "fever"},
  {"key": "vomiting", "label": {"en": "Vomiting", "te": "వాంతులు", "hi": "उल्टी"}, "urgent": false, "phrase": "vomiting"},
  {"key": "loose_motions", "label": {"en": "Loose motions", "te": "విరేచనాలు", "hi": "दस्त"}, "urgent": false, "phrase": "loose motions"},
  {"key": "headache", "label": {"en": "Headache", "te": "తలనొప్పి", "hi": "सिरदर्द"}, "urgent": false, "phrase": "headache"},
  {"key": "fits", "label": {"en": "Fits / seizure", "te": "ఫిట్స్", "hi": "दौरा पड़ना"}, "urgent": true, "phrase": "fits"},
  {"key": "fainting", "label": {"en": "Fainting", "te": "స్పృహ తప్పడం", "hi": "बेहोशी"}, "urgent": false, "phrase": "fainting"},
  {"key": "bleeding", "label": {"en": "Bleeding", "te": "రక్తస్రావం", "hi": "खून बहना"}, "urgent": false, "phrase": "bleeding"},
  {"key": "injury", "label": {"en": "Injury / fall", "te": "గాయం / పడిపోవడం", "hi": "चोट / गिरना"}, "urgent": false, "phrase": "injury after fall"},
  {"key": "snake_bite", "label": {"en": "Snake bite", "te": "పాము కాటు", "hi": "साँप का काटना"}, "urgent": true, "phrase": "snake bite"},
  {"key": "animal_bite", "label": {"en": "Dog / animal bite", "te": "కుక్క కాటు", "hi": "कुत्ते का काटना"}, "urgent": false, "phrase": "dog bite"},
  {"key": "stomach_pain", "label": {"en": "Stomach pain", "te": "కడుపు నొప్పి", "hi": "पेट दर्द"}, "urgent": false, "phrase": "stomach pain"},
  {"key": "burns", "label": {"en": "Burns", "te": "కాలిన గాయాలు", "hi": "जलना"}, "urgent": false, "phrase": "burns"},
  {"key": "weak_side", "label": {"en": "Weakness one side", "te": "ఒక వైపు బలహీనత", "hi": "एक तरफ़ कमज़ोरी"}, "urgent": true, "phrase": "one side of body weak"},
  {"key": "eye", "label": {"en": "Eye problem", "te": "కంటి సమస్య", "hi": "आँख की समस्या"}, "urgent": false, "phrase": "eye problem"},
  {"key": "cough", "label": {"en": "Cough", "te": "దగ్గు", "hi": "खाँसी"}, "urgent": false, "phrase": "cough"},
  {"key": "rash", "label": {"en": "Rash", "te": "దద్దుర్లు", "hi": "चकत्ते"}, "urgent": false, "phrase": "rash"},
  {"key": "poison", "label": {"en": "Swallowed poison", "te": "విషం తాగారు", "hi": "ज़हर खाया"}, "urgent": true, "phrase": "swallowed poison"},
  {"key": "preg_bleed", "label": {"en": "Bleeding in pregnancy", "te": "గర్భంలో రక్తస్రావం", "hi": "गर्भ में खून आना"}, "urgent": true, "phrase": "bleeding in pregnancy"},
]
const SEX: KioskOptions['sex'] = [
  {"value": "M", "label": {"en": "Male", "te": "పురుషుడు", "hi": "पुरुष"}},
  {"value": "F", "label": {"en": "Female", "te": "స్త్రీ", "hi": "महिला"}},
  {"value": "Other", "label": {"en": "Other", "te": "ఇతర", "hi": "अन्य"}},
]

const drafts: KioskDraft[] = []

const FAQ = {
  departments_simulated: true,
  items: [
    { id: 'hours', q: { en: 'When is the OPD open?', hi: 'OPD कब खुला रहता है?', te: 'OPD ఎప్పుడు తెరిచి ఉంటుంది?' },
      a: { en: '08:00 to 14:00, Monday to Saturday. On Sundays and on Independence Day there is a short session, 08:00 to 11:00.', hi: 'सोमवार से शनिवार, सुबह 08:00 से दोपहर 14:00 तक।', te: 'సోమవారం నుండి శనివారం వరకు, ఉదయం 08:00 నుండి మధ్యాహ్నం 14:00 వరకు.' }, departments: [] },
    { id: 'departments', q: { en: 'Where is each department?', hi: 'कौन सा विभाग कहाँ है?', te: 'ఏ విభాగం ఎక్కడ ఉంది?' },
      a: { en: 'Rooms and floors below are a demo layout (simulated).', hi: 'नीचे दिए कमरे डेमो लेआउट हैं (सिम्युलेटेड)।', te: 'కింది గదులు డెమో లేఅవుట్ (అనుకరణ).' },
      departments: [{ department: 'Dental', room: 'OPD 15', floor: 3, en: 'Third floor, near the stairs', hi: 'तीसरी मंज़िल, सीढ़ियों के पास', te: 'మూడో అంతస్తు, మెట్ల దగ్గర' }] },
  ],
}

export const handlers = [
  http.get(api('/kiosk/faq'), () => HttpResponse.json(FAQ)),
  http.get(api('/kiosk/options'), () => {
    const body: KioskOptions = {
      languages: ['te', 'hi', 'en'],
      problems: PROBLEMS.map(({ key, label, urgent }) => ({ key, label, urgent })),
      sex: SEX,
      age_range: [0, 120],
      idle_reset_s: 60,
      other_max_chars: 300,
    }
    return HttpResponse.json(body)
  }),
  http.post(api('/kiosk/drafts'), async ({ request }) => {
    const body = (await request.json()) as DraftIn
    const picked = body.problems.map((k) => PROBLEMS.find((p) => p.key === k))
    if (picked.some((p) => !p)) return HttpResponse.json({ detail: 'unknown problem keys' }, { status: 422 })
    const problems = picked.filter((p): p is (typeof PROBLEMS)[number] => !!p)
    const urgent = problems.filter((p) => p.urgent).map((p) => p.key)
    const code = `K-${drafts.length + 1}`
    const id = drafts.length + 1
    const complaint = [problems.map((p) => p.phrase).join(', '), body.other_text.trim()].filter(Boolean).join('; ')
    drafts.push({
      id, code, status: 'open', created_at: new Date().toISOString(), lang: body.lang, speaker: body.speaker,
      problems: body.problems, problem_labels: problems.map((p) => p.label.en), urgent, other_text: body.other_text.trim(), consent: body.consent,
      draft: {
        age_years: String(body.age_years), age_months: '', sex: body.sex, pregnant: '',
        arrival_mode: body.speaker === 'family' ? 'brought by family' : 'walk-in', chief_complaint: complaint,
        known_conditions: '', current_medications: '', bp_systolic: '', bp_diastolic: '', pulse_bpm: '', temp_c: '', spo2_pct: '', weight_kg: '',
      },
    })
    feed.broadcast(JSON.stringify({ type: 'kiosk.draft', id, code }))
    if (urgent.length) feed.broadcast(JSON.stringify({ type: 'kiosk.urgent', id, code, problems: problems.map((p) => p.label.en) }))
    const receipt: Receipt = { id, code, urgent: urgent.length > 0 }
    return (await delay(40), HttpResponse.json(receipt))
  }),
  http.get(api('/kiosk/drafts'), () =>
    HttpResponse.json(drafts.filter((d) => d.status === 'open').sort((a, b) => Number(!a.urgent.length) - Number(!b.urgent.length) || a.id - b.id)),
  ),
  http.post(api('/kiosk/drafts/:id/consume'), ({ params }) => {
    const d = drafts.find((x) => x.id === Number(params.id))
    if (!d) return HttpResponse.json({ detail: 'no such draft' }, { status: 404 })
    if (d.status !== 'open') return HttpResponse.json({ detail: `${d.code} is already ${d.status}` }, { status: 409 })
    d.status = 'consumed'
    return HttpResponse.json(d)
  }),
]
