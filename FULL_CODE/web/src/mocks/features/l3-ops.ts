/** MSW handlers for F8 (picked up by the scaffold's mocks glob). Day totals follow the pack's shape; the rest is made up. */
import { delay, http, HttpResponse } from 'msw'
import type { Count, OpsDay, OpsOverview } from '@/api/features/l3-ops'

const api = (path: string) => `*/api${path}`
const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const ARRIVALS = [1124, 899, 821, 842, 827, 734, 249, 1165, 931, 872, 850, 833, 269, 274, 1156, 905, 806, 776, 821, 768, 257, 1142, 907, 942, 867, 656, 762, 256, 1134, 888, 900, 887, 835, 724, 284, 1133, 960, 871]
const HOUR_SHAPE = [0.15, 0.22, 0.24, 0.17, 0.15, 0.07]

const dateOf = (i: number) => new Date(Date.UTC(2026, 7, 3 + i)).toISOString().slice(0, 10)
const weekday = (date: string) => WD[new Date(`${date}T00:00:00Z`).getUTCDay()]!
const split = (date: string) => (date <= '2026-08-22' ? 'train' : date <= '2026-08-29' ? 'holdout' : 'test')
const session = (date: string) => (date === '2026-08-15' ? 'Independence Day' : weekday(date) === 'Sun' ? 'Sunday' : null)

function counts(source: OpsDay['level_mix']['source'], pairs: Array<[string, number]>): OpsDay['level_mix'] {
  const total = pairs.reduce((a, [, n]) => a + n, 0)
  const items: Count[] = pairs.map(([key, count]) => ({ key, count, share: +(count / total).toFixed(4) }))
  return { source, total, items }
}

export function mockOverview(): OpsOverview {
  const days = ARRIVALS.map((n, i) => {
    const date = dateOf(i)
    return { date, weekday: weekday(date), split: split(date), session: session(date), arrivals: n, emergencies: Math.round(n * 0.05), abstains: Math.round(n * 0.1) }
  })
  const regular = days.filter((d) => d.session !== 'Independence Day')
  const order = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  const avg = order.map((w) => {
    const ds = regular.filter((d) => d.weekday === w)
    return { weekday: w, days: ds.length, mean_arrivals: +(ds.reduce((a, d) => a + d.arrivals, 0) / ds.length).toFixed(1) }
  })
  const heatmap = avg.flatMap((a) => HOUR_SHAPE.map((s, i) => ({ weekday: a.weekday, hour: 8 + i, mean_arrivals: +(a.mean_arrivals * s).toFixed(1) })))
  return { days, weekday_averages: avg, heatmap, sources: { arrivals: 'pack', emergencies: 'pipeline', abstains: 'pipeline' } }
}

export function mockDay(date: string): OpsDay | null {
  const i = ARRIVALS.findIndex((_, k) => dateOf(k) === date)
  if (i < 0) return null
  const n = ARRIVALS[i]!
  const hours = HOUR_SHAPE.map((s, k) => ({ hour: 8 + k, count: Math.round(n * s) }))
  const peak = hours.reduce((a, b) => (b.count > a.count ? b : a))
  const share = (f: number) => Math.round(n * f)
  return {
    date, weekday: weekday(date), split: split(date), session: session(date),
    arrivals: { source: 'pack', value: n },
    emergencies: { source: 'pipeline', value: share(0.05) },
    abstains: { source: 'pipeline', value: share(0.1) },
    arrivals_by_hour: { source: 'pack', items: hours },
    peak_hour: { source: 'pack', hour: peak.hour, count: peak.count },
    level_mix: counts('pipeline', [['1', share(0.005)], ['2', share(0.045)], ['ABSTAIN', share(0.1)], ['3', share(0.12)], ['4', share(0.55)], ['5', share(0.18)]]),
    department_load: counts('pipeline', [['General Medicine', share(0.38)], ['Paediatrics', share(0.12)], ['General Surgery', share(0.09)], ['Orthopaedics', share(0.08)], ['Emergency/Casualty', share(0.05)], ['Ophthalmology', share(0.05)]]),
    top_flags: counts('pipeline', [['RF_CHEST_PAIN_CARDIAC', 6], ['RF_ALTERED_SENSORIUM', 5], ['RF_SEIZURE', 4], ['RF_SNAKEBITE', 2]]),
    language_mix: counts('pipeline', [['hinglish', share(0.52)], ['en', share(0.28)], ['hi-deva', share(0.05)], ['te-latn', share(0.04)], ['unknown', share(0.04)]]),
    age_bands: counts('pack', [['<1', share(0.03)], ['1-4', share(0.06)], ['5-14', share(0.07)], ['15-49', share(0.57)], ['50-64', share(0.15)], ['65+', share(0.12)]]),
    arrival_modes: counts('pack', [['walk-in', share(0.82)], ['brought by family', share(0.14)], ['ambulance-referred', share(0.04)]]),
    fcfs_vs_nexus: { source: 'simulation', doctors: 2, emergency_median: { fcfs: 38, nexus: 0.3 }, all_p90: { fcfs: 63, nexus: 77 } },
  } // prettier-ignore
}

export const handlers = [
  http.get(api('/ops/overview'), async () => (await delay(120), HttpResponse.json(mockOverview()))),
  http.get(api('/ops/day'), async ({ request }) => {
    const date = new URL(request.url).searchParams.get('date') ?? '2026-08-25'
    await delay(150)
    const day = mockDay(date)
    return day ? HttpResponse.json(day) : HttpResponse.json({ detail: `no arrivals on ${date}` }, { status: 404 })
  }),
]
