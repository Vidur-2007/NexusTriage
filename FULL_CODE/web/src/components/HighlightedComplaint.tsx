import type { FlagHit, ShapItem } from '@/api/types'
import { marksFrom, segments } from '@/lib/spans'

/** The complaint with lexicon hits (red underline) and SHAP words (tinted by direction). */
export function HighlightedComplaint({ text, flags, shap }: { text: string; flags: FlagHit[]; shap: ShapItem[] }) {
  if (!text.trim()) return <p className="text-sm italic text-muted">No complaint text.</p>
  const segs = segments(text, marksFrom(flags, shap))
  return (
    <p className="text-[15px] leading-relaxed">
      {segs.map((s, i) => {
        if (!s.kinds.length) return <span key={i}>{s.text}</span>
        const flag = s.kinds.includes('flag')
        const up = s.kinds.includes('shap-up')
        const down = s.kinds.includes('shap-down')
        return (
          <mark
            key={i}
            data-kinds={s.kinds.join(' ')}
            title={s.titles.join('\n')}
            className={[
              'rounded-sm px-0.5 text-text',
              up ? 'bg-l2/25' : down ? 'bg-l5/25' : 'bg-transparent',
              flag ? 'underline decoration-l1 decoration-2 underline-offset-4' : '',
            ].join(' ')}
          >
            {s.text}
          </mark>
        )
      })}
    </p>
  )
}
