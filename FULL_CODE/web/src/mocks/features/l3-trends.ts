/** MSW handlers for F20 and F21. Made-up counts shaped like the pack (38 days, Sundays marked); not pack data. */
import { delay, http, HttpResponse } from 'msw'
import type { TrendPoint, TrendsResponse } from '@/api/features/l3-trends'
import { mockOverview } from './l3-ops'

const SERIES: Array<[string, string, number]> = [
  ['fever', 'fever duration read by our pipeline or complaint words', 27],
  ['dengue_warning', 'red flag RF_DENGUE_WARNING', 0.2],
  ['diarrhoea_vomiting', 'red flag RF_SEVERE_DEHYDRATION or complaint words', 5.5],
  ['snakebite', 'red flag RF_SNAKEBITE', 0.15],
  ['scorpion', 'red flag RF_SCORPION_STING', 0.03],
  ['dog_bite', 'complaint words', 1.2],
  ['heat', 'red flag RF_HEAT_STROKE', 0.02],
]
const EXTRA = [3, 6, 10, 15, 20]

export function mockTrends(simulate = false): TrendsResponse {
  const days = mockOverview().days
  const series = SERIES.map(([key, rule, rate]) => {
    const history: number[] = []
    const points: TrendPoint[] = days.map((d, i) => {
      const synthetic = simulate && key === 'dengue_warning' ? (EXTRA[i - (days.length - EXTRA.length)] ?? 0) : 0
      const count = Math.round((d.arrivals * rate * (1 + 0.08 * Math.sin(i))) / 100) + synthetic
      const r = +((100 * count) / d.arrivals).toFixed(3)
      const reduced = d.session != null
      const base = history.slice(-7)
      const mean = base.length === 7 ? base.reduce((a, b) => a + b, 0) / 7 : null
      const sd = mean == null ? 0 : Math.max(Math.sqrt(base.reduce((a, b) => a + (b - mean) ** 2, 0) / 7), 0.25)
      const threshold = mean == null ? null : +(mean + 2 * sd).toFixed(3)
      const spike = !reduced && threshold != null && count >= 5 && r > threshold
      if (!reduced && !spike) history.push(r)
      return { date: d.date, arrivals: d.arrivals, count, synthetic, rate: r, baseline: mean == null ? null : +mean.toFixed(3), threshold, reduced_session: reduced, spike }
    })
    return { key, rule, points, spike_days: points.filter((p) => p.spike).map((p) => p.date) }
  })
  return {
    start: days[0]!.date, end: days.at(-1)!.date,
    spike_rule: 'count >= 5 and rate per 100 arrivals > mean + 2.0 SD of the previous 7 regular OPD days (Sundays and holidays not judged)',
    simulated: simulate, simulated_series: simulate ? 'dengue_warning' : null,
    any_spike: series.some((s) => s.spike_days.length > 0), series,
    source: 'Mock data.',
  }
}

export const handlers = [
  http.get('*/api/trends', async ({ request }) => {
    await delay(150)
    return HttpResponse.json(mockTrends(new URL(request.url).searchParams.get('simulate_outbreak') === 'true'))
  }),
  http.get('*/api/briefing', ({ request }) => {
    const date = new URL(request.url).searchParams.get('date') ?? ''
    return new HttpResponse(`<!doctype html><title>Briefing ${date}</title><h1>Daily OPD briefing · ${date}</h1><p>Mock briefing.</p>`, { headers: { 'Content-Type': 'text/html' } })
  }),
]
