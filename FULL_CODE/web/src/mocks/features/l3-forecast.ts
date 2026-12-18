/** MSW handlers for F36. Made-up numbers in the server's shape; not pack data. */
import { delay, http, HttpResponse } from 'msw'
import type { Capacity, DayForecast, Evaluation, Recommendation } from '@/api/features/l3-forecast'

const HOURS = [8, 9, 10, 11, 12, 13]

export const mockForecast = (date = '2026-08-24'): DayForecast => ({
  date, weekday: 'Mon', profile: 'Mon', session: null, total: 1148.3,
  hours: [206, 290, 260, 190, 130, 72].map((value, i) => ({ hour: HOURS[i]!, value })),
  emergency_share: 0.055, emergencies: 62.7,
  departments: { 'General Medicine': 404, 'Nurse review': 141.4, 'General Surgery': 107.9, Paediatrics: 100 },
  age_groups: { '15-49': 645.7, '50-64': 166, '65+': 140, '5-14': 97, '1-4': 73, '<1': 26.6 },
  actual_total: 1142, actual_hours: [200, 300, 250, 195, 125, 72].map((value, i) => ({ hour: HOURS[i]!, value })),
})

export const mockEvaluation = (): Evaluation => ({
  train: '2026-08-03 – 2026-08-22', holdout: '2026-08-23 – 2026-08-29', pipeline_hash: 'mock',
  days: [
    { date: '2026-08-23', weekday: 'Sun', actual: 257, profile: 264, last_week: 274, profile_ape: 0.0272, last_week_ape: 0.0661 },
    { date: '2026-08-24', weekday: 'Mon', actual: 1142, profile: 1148.3, last_week: 1156, profile_ape: 0.0055, last_week_ape: 0.0123 },
    { date: '2026-08-28', weekday: 'Fri', actual: 656, profile: 827, last_week: 821, profile_ape: 0.2607, last_week_ape: 0.2515 },
  ],
  hours: HOURS.map((hour, i) => ({ hour, profile_mape: [0.0975, 0.1117, 0.1407, 0.0745, 0.094, 0.1435][i]!, last_week_mape: [0.1418, 0.1396, 0.1434, 0.0744, 0.118, 0.192][i]! })),
  profile_mape: 0.0685, last_week_mape: 0.0842,
})

export const mockCapacity = (late = true): Capacity => ({
  now: '11:30', close: '14:00', doctors: 2, waiting: late ? 120 : 4, queued_work_min: late ? 98.8 : 3.3, expected_arrivals: 339.2, expected_work_min: 279.4,
  doctor_min_left: 300, clears_at: late ? '14:39' : '14:00', closed: false, minutes_after_close: late ? 39.1 : 0, mean_consult_min: 0.82,
  casualty_beds: 6, casualty_occupied: 2, casualty_simulated: true, source: 'mock',
})

const c = (doctors: number, extra: [string, string, number] | null, hours: number, all: number) => ({
  label: '', doctors, roster: extra ? [{ start: extra[0], end: extra[1], doctors: extra[2] }] : [], doctor_hours: hours, emergency_p90: 1, all_p90: all, meets: all <= 60,
})

export const mockStaffing = (): Recommendation[] => [
  { weekday: 'Mon', based_on: '2026-08-17', forecast_total: 1148.3, best: c(2, ['10:00', '12:00', 4], 16, 47.1), brief: c(2, null, 16, 161.7), line: 'Mondays: 4 doctors 10:00–12:00, 2 the rest of the day.', simulated: true },
  { weekday: 'Wed', based_on: '2026-08-19', forecast_total: 833, best: c(2, null, 11.8, 44), brief: c(2, null, 11.8, 44), line: 'Wednesdays: 2 doctors all day.', simulated: true },
]

export const handlers = [
  http.get('*/api/forecast', async ({ request }) => {
    await delay(100)
    return HttpResponse.json(mockForecast(new URL(request.url).searchParams.get('date') ?? undefined))
  }),
  http.get('*/api/forecast/evaluation', () => HttpResponse.json(mockEvaluation())),
  http.get('*/api/forecast/capacity', () => HttpResponse.json(mockCapacity())),
  http.get('*/api/forecast/staffing', async () => {
    await delay(300)
    return HttpResponse.json(mockStaffing())
  }),
]
