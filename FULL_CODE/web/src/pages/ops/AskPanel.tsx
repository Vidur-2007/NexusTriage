/** F19 "Ask the data": plain-words question → fixed template; says how it read the question and where the numbers come from. */
import { MessageCircleQuestion, Send } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Bar, BarChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ApiError } from '@/api/client'
import { MAX_QUESTION, useAsk, type Answer, type Cell } from '@/api/features/l3-analytics'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT, type MessageKey } from '@/i18n'
import { SourceChip } from './Panel'

/** Sent in English (the matcher's language); shown in the reader's language. */
const EXAMPLES: { key: MessageKey; q: string }[] = [
  { key: 'f.analytics.ex.busiest', q: 'What was the busiest hour on 10 Aug?' },
  { key: 'f.analytics.ex.departments', q: 'Which departments were busiest on 25 Aug?' },
  { key: 'f.analytics.ex.levels', q: 'Level mix in the holdout week' },
  { key: 'f.analytics.ex.wait', q: 'Median emergency wait under FCFS on 25 Aug' },
  { key: 'f.analytics.ex.fever', q: 'Fever trend in August' },
  { key: 'f.analytics.ex.compare', q: 'Compare 10 Aug and 16 Aug' },
]

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')

function useAnswerT() {
  const t = useT()
  const has = useCallback((key: string) => t(key as MessageKey) !== key, [t])
  /** A server term (column, row label, note, department, series, policy) in the reader's language, if we know it. */
  const term = useCallback(
    (raw: Cell): string => {
      if (raw == null) return '—'
      if (typeof raw === 'number') return raw.toLocaleString()
      for (const key of [`f.analytics.term.${slug(raw)}`, `f.overload.dept.${raw}`]) if (has(key)) return t(key as MessageKey)
      return raw
    },
    [t, has],
  )
  const vars = useCallback(
    (a: Answer, v: Record<string, string>) => {
      const out: Record<string, string> = { ...v }
      if (a.params.series) out.series = has(`f.trends.series.${a.params.series}`) ? t(`f.trends.series.${a.params.series}` as MessageKey) : (v.series ?? a.params.series)
      const policy = a.params.policy ?? 'nexus'
      if ('policy' in v && a.params.template === 'median_wait') {
        out.policy = t(`f.analytics.policy.${policy}` as MessageKey)
        out.other_policy = t(`f.analytics.policy.${policy === 'nexus' ? 'fcfs' : 'nexus'}` as MessageKey)
      }
      for (const k of ['top', 'dept']) if (v[k]) out[k] = term(v[k])
      return out
    },
    [t, has, term],
  )
  const readAs = (a: Answer) => {
    const key = `f.analytics.readAs.${a.params.template}`
    return has(key) ? t(key as MessageKey, vars(a, a.read_as_vars)) : a.read_as
  }
  const sentence = (a: Answer) => (has(a.sentence_key) ? t(a.sentence_key as MessageKey, vars(a, a.sentence_vars)) : a.sentence)
  return { t, term, readAs, sentence }
}

function AnswerChart({ a, term }: { a: Answer; term: (c: Cell) => string }) {
  if (!a.chart) return null
  const xi = a.table.columns.indexOf(a.chart.x)
  const yi = a.table.columns.indexOf(a.chart.y)
  if (xi < 0 || yi < 0) return null
  const data = a.table.rows.map((r) => ({ x: typeof r[xi] === 'string' && a.params.template === 'department_load' ? term(r[xi]) : String(r[xi] ?? ''), y: Number(r[yi] ?? 0) }))
  const axis = { tick: { fontSize: 11, fill: 'var(--color-muted)' }, stroke: 'var(--color-hairline)' }
  return (
    <div className="h-48" data-chart={a.chart.kind}>
      <ResponsiveContainer width="100%" height="100%">
        {a.chart.kind === 'bar' ? (
          <BarChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
            <XAxis dataKey="x" {...axis} interval="preserveStartEnd" />
            <YAxis {...axis} allowDecimals={false} />
            <Tooltip cursor={{ fill: 'var(--color-track)' }} contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', fontSize: 12 }} />
            <Bar dataKey="y" name={term(a.chart.y)} fill="var(--color-accent)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </BarChart>
        ) : (
          <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
            <XAxis dataKey="x" {...axis} interval="preserveStartEnd" />
            <YAxis {...axis} />
            <Tooltip cursor={{ fill: 'var(--color-track)' }} contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', fontSize: 12 }} />
            <Line dataKey="y" name={term(a.chart.y)} stroke="var(--color-accent)" dot={false} strokeWidth={2} isAnimationActive={false} />
          </LineChart>
        )}
      </ResponsiveContainer>
    </div>
  )
}

function AnswerView({ a }: { a: Answer }) {
  const { t, term, readAs, sentence } = useAnswerT()
  const llm = a.mapped_by.startsWith('llm:')
  return (
    <div className="mt-4 space-y-3" aria-live="polite">
      <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <span>{t('f.analytics.readAs', { text: readAs(a) })}</span>
        <span title={t(llm ? 'f.analytics.mapped.llmHint' : 'f.analytics.mapped.keywordsHint')} className="rounded-full border hairline px-2 py-0.5">
          {llm ? t('f.analytics.mapped.llm', { provider: a.mapped_by.slice(4) }) : t('f.analytics.mapped.keywords')}
        </span>
        {a.sources.map((s) => <SourceChip key={s} source={s} />)}
        {a.simulated && <SimulatedTag tooltip={t('f.analytics.simulatedHint')} />}
      </p>
      <p className="text-base font-medium" data-answer>{sentence(a)}</p>
      <AnswerChart a={a} term={term} />
      {a.table.rows.length > 0 && (
        <div className="max-h-64 overflow-auto rounded-lg border hairline">
          <table className="tabular w-full text-sm">
            <thead className="sticky top-0 bg-surface text-left text-xs text-muted">
              <tr>{a.table.columns.map((c, i) => <th key={i} className="px-3 py-1.5 font-medium">{c ? term(c) : ''}</th>)}</tr>
            </thead>
            <tbody>
              {a.table.rows.map((r, i) => (
                <tr key={i} className="border-t hairline">{r.map((c, j) => <td key={j} className="px-3 py-1">{term(c)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-muted">{t('f.analytics.honest')}</p>
    </div>
  )
}

export function AskPanel() {
  const t = useT()
  const ask = useAsk()
  const [q, setQ] = useState('')
  const send = (question: string) => {
    const text = question.trim()
    if (text.length >= 3) ask.mutate(text)
  }
  const status = ask.error instanceof ApiError ? ask.error.status : null
  return (
    <section aria-label={t('f.analytics.title')} className="rounded-[14px] border hairline bg-surface/60 p-5">
      <h2 className="mb-3 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted">
        <MessageCircleQuestion aria-hidden className="size-4" /> {t('f.analytics.title')}
      </h2>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          // A translated example chip still goes to the server in English.
          send(EXAMPLES.find((ex) => t(ex.key) === q.trim())?.q ?? q)
        }}
      >
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          maxLength={MAX_QUESTION}
          placeholder={t('f.analytics.placeholder')}
          aria-label={t('f.analytics.label')}
          className="h-10 min-w-0 flex-1 rounded-lg border hairline bg-surface px-3 text-sm"
        />
        <button type="submit" disabled={ask.isPending || q.trim().length < 3} className="inline-flex h-10 items-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-bg disabled:opacity-50">
          <Send aria-hidden className="size-4" /> {t('f.analytics.ask')}
        </button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2">
        <span className="text-xs text-muted">{t('f.analytics.try')}</span>
        {EXAMPLES.map((ex) => (
          <button
            key={ex.key}
            type="button"
            onClick={() => {
              setQ(t(ex.key))
              send(ex.q)
            }}
            className="rounded-full border hairline px-2.5 py-0.5 text-xs hover:border-accent"
          >
            {t(ex.key)}
          </button>
        ))}
      </div>
      {ask.isPending && <div className="skeleton mt-4 h-20" aria-label={t('f.analytics.thinking')} />}
      {ask.isError && (
        <p role="alert" className="mt-4 text-sm text-l2">
          {status === 422 ? t('f.analytics.err.unmapped') : status === 404 ? t('f.analytics.err.noData') : status === 503 ? t('f.analytics.err.noPack') : t('f.analytics.err.other')}
        </p>
      )}
      {ask.data && !ask.isPending && <AnswerView a={ask.data} />}
    </section>
  )
}
