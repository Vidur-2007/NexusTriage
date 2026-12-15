/** Complaint span segmentation for HighlightedComplaint (lexicon spans + SHAP spans). */
import type { FlagHit, ShapItem, Span } from '@/api/types'

export interface Mark {
  span: Span
  kind: 'flag' | 'shap-up' | 'shap-down'
  title: string
}

export interface Segment {
  text: string
  kinds: Mark['kind'][]
  titles: string[]
}

/** Splits the complaint at every span boundary; each segment lists the marks covering it. */
export function segments(text: string, marks: Mark[]): Segment[] {
  const valid = marks.filter(({ span: [a, b] }) => a >= 0 && b <= text.length && a < b)
  const cuts = new Set([0, text.length])
  for (const { span } of valid) {
    cuts.add(span[0])
    cuts.add(span[1])
  }
  const points = [...cuts].sort((a, b) => a - b)
  const out: Segment[] = []
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i]!
    const b = points[i + 1]!
    const covering = valid.filter(({ span }) => span[0] <= a && b <= span[1])
    out.push({ text: text.slice(a, b), kinds: covering.map((m) => m.kind), titles: covering.map((m) => m.title) })
  }
  return out
}

export function marksFrom(flags: FlagHit[], shap: ShapItem[]): Mark[] {
  return [
    ...flags.filter((f) => f.span).map((f) => ({ span: f.span!, kind: 'flag' as const, title: `${f.code}${f.context_rule ? `: ${f.context_rule}` : ''}` })),
    ...shap
      .filter((s) => s.span)
      .map((s) => ({ span: s.span!, kind: s.value >= 0 ? ('shap-up' as const) : ('shap-down' as const), title: `${s.feature} ${s.value >= 0 ? '+' : ''}${s.value.toFixed(2)}` })),
  ]
}

