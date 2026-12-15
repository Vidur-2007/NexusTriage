import { BookOpen } from 'lucide-react'
import { Children, isValidElement, type ReactNode } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useModelCard } from '@/api/hooks'

const slug = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/(^-|-$)/g, '')

function text(node: ReactNode): string {
  return Children.toArray(node)
    .map((c) => (typeof c === 'string' || typeof c === 'number' ? String(c) : isValidElement<{ children?: ReactNode }>(c) ? text(c.props.children) : ''))
    .join('')
}

/** GET /api/model-card (markdown, Part B) with a sticky table of contents. */
export function Component() {
  const { data, isPending, isError } = useModelCard()
  const headings = (data ?? '').split('\n').filter((l) => /^##\s/.test(l)).map((l) => l.replace(/^##\s+/, '').trim())
  return (
    <div className="mx-auto grid max-w-[1200px] gap-10 lg:grid-cols-[14rem_minmax(0,1fr)]">
      <nav aria-label="Contents" className="lg:sticky lg:top-20 lg:self-start">
        <p className="mb-3 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted"><BookOpen aria-hidden className="size-4" /> Contents</p>
        <ol className="space-y-1.5 text-sm">
          {headings.map((h) => <li key={h}><a href={`#${slug(h)}`} className="text-muted hover:text-accent">{h}</a></li>)}
        </ol>
      </nav>
      <article className="min-w-0">
        {isPending && <div className="space-y-3"><div className="skeleton h-10 w-2/3" /><div className="skeleton h-40" /></div>}
        {isError && <p className="text-l1">Could not load the model card.</p>}
        {data && (
          <Markdown
            remarkPlugins={[remarkGfm]}
            components={{
              h1: ({ children }) => <h1 className="font-display text-3xl font-semibold tracking-tight">{children}</h1>,
              h2: ({ children }) => <h2 id={slug(text(children))} className="mt-10 scroll-mt-20 border-t hairline pt-6 font-display text-xl font-semibold">{children}</h2>,
              h3: ({ children }) => <h3 className="mt-6 font-semibold">{children}</h3>,
              p: ({ children }) => <p className="mt-3 leading-relaxed text-text/90">{children}</p>,
              ul: ({ children }) => <ul className="mt-3 list-disc space-y-1 pl-5 marker:text-muted">{children}</ul>,
              ol: ({ children }) => <ol className="mt-3 list-decimal space-y-1 pl-5 marker:text-muted">{children}</ol>,
              blockquote: ({ children }) => <blockquote className="mt-4 rounded-r-lg border-l-4 border-violet bg-violet/10 px-4 py-2 text-sm">{children}</blockquote>,
              code: ({ children }) => <code className="tabular rounded bg-raised px-1 py-0.5 text-[0.9em]">{children}</code>,
              table: ({ children }) => <div className="mt-4 overflow-x-auto"><table className="w-full text-sm">{children}</table></div>,
              th: ({ children }) => <th className="border-b hairline py-2 pr-4 text-left text-xs font-medium text-muted">{children}</th>,
              td: ({ children }) => <td className="border-b hairline py-2 pr-4">{children}</td>,
              a: ({ children, href }) => <a href={href} className="text-accent underline-offset-4 hover:underline">{children}</a>,
            }}
          >
            {data}
          </Markdown>
        )}
      </article>
    </div>
  )
}
