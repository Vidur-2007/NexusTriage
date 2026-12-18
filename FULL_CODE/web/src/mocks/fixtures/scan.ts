/** Paper form scan fixture (mocks on): staff vitals 150/92, 104, 37.0 °C, SpO2 95, 68 kg; chest pain + breathing for 2 days, 58 M, brought by family. */
import type { FormScan, ScanStatus } from '@/api/types'

const svg = (body: string, w: number, h: number) =>
  `data:image/svg+xml;utf8,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">${body}</svg>`)}`

const corners = [[6, 6], [189, 6], [6, 276], [189, 276]].map(([x, y]) => `<rect x="${x}" y="${y}" width="9" height="9"/>`).join('')
const lines = Array.from({ length: 18 }, (_, i) => `<rect x="20" y="${30 + i * 13}" width="${120 + ((i * 37) % 50)}" height="2" fill="#bbb"/>`).join('')
const PAGE = svg(`<rect width="210" height="297" fill="#fff"/>${corners}<rect x="85" y="8" width="40" height="4"/>${lines}`, 210, 297)
const CROP = svg(
  '<rect width="1000" height="140" fill="#fff" stroke="#999" stroke-width="3"/><text x="40" y="85" font-family="cursive" font-size="44" fill="#223">pain since morning, sweating</text>',
  1000,
  140,
)
const EMPTY_CROP = svg('<rect width="1000" height="160" fill="#fff" stroke="#999" stroke-width="3"/>', 1000, 160)

const guess = (value: string | null, confidence: number, note = ''): FormScan['fields'][string] => ({
  value,
  confidence,
  source: value == null ? 'none' : 'marks',
  note,
})

export const SCAN_STATUS: ScanStatus = { offline: true, handwriting: false, any_form: false }

export const SCAN_FIXTURE: FormScan = {
  template_found: true,
  fields: {
    bp_systolic: guess('150', 1),
    bp_diastolic: guess('92', 1),
    pulse_bpm: guess('104', 0.97),
    temp_c: guess('37.0', 1),
    spo2_pct: guess('95', 1),
    weight_kg: guess('68', 1),
    age_years: guess('58', 1),
    age_months: guess(null, 0.98, 'not marked'),
    days: guess('2', 0.93),
    sex: guess('M', 1),
    pregnant: guess(null, 0.97, 'not marked'),
    arrival_mode: guess('brought by family', 0.64),
  },
  ticked: { problems: ['chest_pain', 'breathing'], conditions: ['diabetes'], medicines: ['insulin'] },
  tick_labels: {
    'problems.chest_pain': { en: 'Chest pain', te: 'ఛాతీ నొప్పి', hi: 'सीने में दर्द' },
    'problems.breathing': { en: 'Breathing trouble', te: 'ఊపిరి ఆడటం లేదు', hi: 'साँस की तकलीफ़' },
    'conditions.diabetes': { en: 'Diabetes / sugar', te: 'షుగర్', hi: 'शुगर' },
    'medicines.insulin': { en: 'Insulin', te: 'ఇన్సులిన్', hi: 'इंसुलिन' },
  },
  draft: {
    age_years: '58',
    age_months: '',
    sex: 'M',
    pregnant: '',
    arrival_mode: 'brought by family',
    chief_complaint: 'chest pain, struggling to breathe for 2 days',
    known_conditions: 'diabetes',
    current_medications: 'insulin',
    bp_systolic: '150',
    bp_diastolic: '92',
    pulse_bpm: '104',
    temp_c: '37.0',
    spo2_pct: '95',
    weight_kg: '68',
  },
  crops: { describe: CROP, medicines: EMPTY_CROP },
  page_preview: PAGE,
  warnings: ['Handwriting in describe not read: check the boxes in the photo'],
}
