import { Flag } from 'lucide-react'

/** RF_ code as a pill; the code itself stays English in every language. */
export function FlagPill({ code, title }: { code: string; title?: string }) {
  return (
    <span title={title} className="tabular inline-flex items-center gap-1 rounded-full border border-l1/40 bg-l1/10 px-2.5 py-1 text-xs text-l1">
      <Flag aria-hidden className="size-3" />
      {code}
    </span>
  )
}
