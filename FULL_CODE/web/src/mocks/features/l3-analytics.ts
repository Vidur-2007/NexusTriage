/** MSW handler for F19. Made-up answers in the server's shape; not pack data. */
import { delay, http, HttpResponse } from 'msw'
import type { Answer, AskParams } from '@/api/features/l3-analytics'

const params = (p: Partial<AskParams> & Pick<AskParams, 'template'>): AskParams => ({ date: null, date2: null, start: null, end: null, policy: null, series: null, ...p })

export function mockAnswer(question: string): Answer | null {
  const q = question.toLowerCase()
  if (q.includes('department')) {
    return {
      question, params: params({ template: 'department_load', date: '2026-08-25' }), mapped_by: 'keywords',
      read_as: 'department load on 25 Aug', read_as_vars: { date: '25 Aug', date2: '', span: '3 Aug – 9 Sep', policy: '', series: '' },
      sentence: 'On 25 Aug, General Medicine had the most patients (346, 43%).', sentence_key: 'f.analytics.answer.department_load',
      sentence_vars: { date: '25 Aug', top: 'General Medicine', n: '346', share: '43%' },
      table: { columns: ['Department', 'Patients', 'Share'], rows: [['General Medicine', 346, '43%'], ['Paediatrics', 160, '20%'], ['General Surgery', 90, '11%']] },
      chart: { kind: 'bar', x: 'Department', y: 'Patients' }, sources: ['pipeline'], simulated: false,
    }
  }
  if (q.includes('wait')) {
    return {
      question, params: params({ template: 'median_wait', date: '2026-08-25', policy: 'fcfs' }), mapped_by: 'keywords',
      read_as: 'median emergency wait (fcfs) on 25 Aug', read_as_vars: { date: '25 Aug', date2: '', span: '', policy: 'fcfs', series: '' },
      sentence: 'Simulated median emergency wait on 25 Aug: 37.8 min under first come, first served (0.2 min under Nexus priority).',
      sentence_key: 'f.analytics.answer.median_wait',
      sentence_vars: { date: '25 Aug', value: '37.8', policy: 'first come, first served', other: '0.2', other_policy: 'Nexus priority' },
      table: { columns: ['Policy', 'Emergency median, min', 'All patients p90, min'], rows: [['first come, first served', 37.8, 61], ['Nexus priority', 0.2, 70]] },
      chart: null, sources: ['simulation'], simulated: true,
    }
  }
  if (q.includes('busiest') || q.includes('hour')) {
    return {
      question, params: params({ template: 'busiest_hour', date: '2026-08-10' }), mapped_by: 'keywords',
      read_as: 'busiest hour on 10 Aug', read_as_vars: { date: '10 Aug', date2: '', span: '', policy: '', series: '' },
      sentence: 'The busiest hour on 10 Aug was 10:00 with 278 arrivals.', sentence_key: 'f.analytics.answer.busiest_hour',
      sentence_vars: { date: '10 Aug', hour: '10:00', n: '278' },
      table: { columns: ['Hour', 'Arrivals'], rows: [['08:00', 120], ['09:00', 240], ['10:00', 278], ['11:00', 200]] },
      chart: { kind: 'bar', x: 'Hour', y: 'Arrivals' }, sources: ['pack'], simulated: false,
    }
  }
  return null
}

export const handlers = [
  http.post('*/api/analytics/ask', async ({ request }) => {
    await delay(200)
    const { question } = (await request.json()) as { question: string }
    const a = mockAnswer(question)
    return a ? HttpResponse.json(a) : HttpResponse.json({ detail: 'could not map the question to a template' }, { status: 422 })
  }),
]
