/** MSW handlers for F24 / F15. Made-up shares and actions; not pack data. */
import { delay, http, HttpResponse } from 'msw'
import type { DisagreementResponse, MonitorResponse, MonitorStat } from '@/api/features/l3-monitor'

const stat = (key: string, label: string, reference: Record<string, number>, live: Record<string, number>, psi: number): MonitorStat => {
  const status = psi < 0.1 ? 'ok' : psi < 0.25 ? 'watch' : 'drift'
  const top = Object.keys({ ...reference, ...live }).sort((a, b) => Math.abs((live[b] ?? 0) - (reference[b] ?? 0)) - Math.abs((live[a] ?? 0) - (reference[a] ?? 0)))[0] ?? null
  return { key, label, reference, live, psi, status, top_category: status === 'ok' ? null : top, line: status === 'ok' ? null : `${label} shifted` }
}

export function mockMonitor(drift = false): MonitorResponse {
  const lang = drift ? { en: 0.2, hinglish: 0.3, 'te-latn': 0.4, 'hi-deva': 0.1 } : { en: 0.26, hinglish: 0.55, 'te-latn': 0.03, 'hi-deva': 0.05 }
  return {
    reference_label: 'holdout 2026-08-23 – 2026-08-29', reference_n: 5533, live_label: drift ? 'file odd.csv' : 'last 200 triages', live_n: 200,
    abstain: { reference: 0.11, live: drift ? 0.24 : 0.12, band: 0.05, status: drift ? 'drift' : 'ok' },
    overall: drift ? 'drift' : 'ok',
    stats: [
      stat('level', 'Level mix', { '1': 0.006, '2': 0.045, '3': 0.063, '4': 0.776, ABSTAIN: 0.11 }, { '1': 0.005, '2': 0.05, '3': 0.06, '4': 0.765, ABSTAIN: 0.12 }, 0.01),
      stat('language', 'Language mix', { en: 0.25, hinglish: 0.56, 'te-latn': 0.026, 'hi-deva': 0.048 }, lang, drift ? 0.61 : 0.02),
      stat('missing_spo2_pct', 'Missing SpO₂', { missing: 0.1, present: 0.9 }, drift ? { missing: 0.9, present: 0.1 } : { missing: 0.11, present: 0.89 }, drift ? 1.75 : 0.0),
    ],
    thresholds: { psi_watch: 0.1, psi_drift: 0.25, abstain_band: 0.05, min_live: 30 },
  }
}

export const mockDisagreement = (): DisagreementResponse => ({
  date: null, visits: 12, accepted: 9, agreed: 9, agreement_rate: 0.75,
  matrix: { '1': { '1': 1 }, '2': { '2': 2, '1': 1 }, '3': {}, '4': { '4': 5, '2': 1 }, '5': {}, ABSTAIN: { ABSTAIN: 1, '3': 1 } },
  by_role: [{ role: 'nurse', visits: 9, agreed: 7, rate: 0.778 }, { role: 'doctor', visits: 3, agreed: 2, rate: 0.667 }],
  top_reasons: [{ text: 'looks pale sweating', count: 2 }],
  disagreements: [{ visit_id: 'OPD-MOCK0001', suggested: '4', final: '2', action: 'escalate', role: 'nurse', reason: 'Looks pale, sweating', at: '2026-12-18T10:00', direction: 'up' }],
  simulated: false,
})

export const handlers = [
  http.get('*/api/monitor', async () => { await delay(120); return HttpResponse.json(mockMonitor()) }),
  http.post('*/api/monitor/file', async () => { await delay(300); return HttpResponse.json(mockMonitor(true)) }),
  http.get('*/api/monitor/disagreement', async () => { await delay(120); return HttpResponse.json(mockDisagreement()) }),
]
