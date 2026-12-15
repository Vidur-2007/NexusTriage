import type { ModelOutput } from '@/api/types'

/** Each model's P(emergency); weight 0 = shown, not voting. */
export function ModelVotes({ model }: { model: ModelOutput }) {
  return (
    <div>
      <ul className="space-y-1.5">
        {model.votes.map((v) => (
          <li key={v.model} className="grid grid-cols-[7rem_1fr_6.5rem] items-center gap-3 text-sm">
            <span className={v.weight ? '' : 'text-muted'}>{v.model}</span>
            <span className="h-2 rounded-full bg-white/5" aria-hidden>
              <span className="block h-full rounded-full bg-violet" style={{ width: `${v.p_emergency * 100}%`, opacity: v.weight ? 1 : 0.35 }} />
            </span>
            <span className="tabular text-right text-xs text-muted">
              {(v.p_emergency * 100).toFixed(0)}% · {v.weight ? `w ${v.weight.toFixed(2)}` : 'not voting'}
            </span>
          </li>
        ))}
      </ul>
      <p className="tabular mt-2 text-xs text-muted">
        Blend ({model.blend_method}): P(emergency) {(model.p_emergency * 100).toFixed(1)}% · models {model.manifest_version}
      </p>
    </div>
  )
}
