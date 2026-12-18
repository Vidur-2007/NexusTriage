/**
 * F25: the primer, the 30 red-flag definitions and the departments, searchable and linkable
 * (/reference#3B, /reference#RF_SNAKEBITE). Read-only, from the data pack. Glossary hints in en/hi/te;
 * Hindi and Telugu are marked as needing proofreading. Owner: L1.
 */
import { BookOpenText, Search } from 'lucide-react'
import { Children, isValidElement, useEffect, useMemo, useState, type ReactNode } from 'react'
import Markdown from 'react-markdown'
import { useLocation } from 'react-router'
import remarkGfm from 'remark-gfm'
import { ApiError } from '@/api/client'
import { useDepartmentDefs, useGlossary, usePrimer, useRedFlagDefs, type PrimerSection } from '@/api/features/l1-reference'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

const has = (q: string, ...texts: string[]) => !q || texts.some((s) => s.toLowerCase().includes(q))

function textOf(node: ReactNode): string {
  return Children.toArray(node).map((c) => (typeof c === 'string' ? c : isValidElement<{ children?: ReactNode }>(c) ? textOf(c.props.children) : '')).join('')
}

function Section({ s, active }: { s: PrimerSection; active: string }) {
  return (
    <section id={s.number} className={cn('scroll-mt-24 rounded-[14px] border hairline p-5', active === s.number && 'border-accent')}>
      <h2 className="font-display text-xl font-semibold">
        <a href={`#${s.number}`} className="text-muted">{s.number}.</a> {s.title}
      </h2>
      <div className="prose-sm mt-3 space-y-2 text-sm leading-relaxed [&_li]:ml-5 [&_li]:list-disc [&_table]:text-xs [&_td]:border [&_td]:px-2 [&_th]:border [&_th]:px-2">
        <Markdown
          remarkPlugins={[remarkGfm]}
          components={{
            h3: ({ children }) => {
              const step = /^Step ([A-Z])/.exec(textOf(children))?.[1]
              const id = step ? `${s.number}${step}` : undefined
              return <h3 id={id} className={cn('mt-4 scroll-mt-24 font-semibold', id && active === id && 'text-accent')}>{id && <a href={`#${id}`} className="mr-1 text-muted">{id}</a>}{children}</h3>
            },
          }}
        >
          {s.markdown}
        </Markdown>
      </div>
    </section>
  )
}

export function Component() {
  const t = useT()
  const lang = useUi((s) => s.lang)
  const { hash } = useLocation()
  const active = decodeURIComponent(hash.slice(1))
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const primer = usePrimer()
  const flags = useRedFlagDefs()
  const depts = useDepartmentDefs()
  const glossary = useGlossary()
  const loaded = Boolean(primer.data && flags.data)

  // A link like /reference#3B or #RF_SNAKEBITE: scroll there once the content is in.
  useEffect(() => {
    if (loaded && active) document.getElementById(active)?.scrollIntoView({ block: 'start' })
  }, [loaded, active])

  const sections = useMemo(() => (primer.data ?? []).filter((s) => has(q, s.title, s.markdown)), [primer.data, q])
  const flagRows = (flags.data ?? []).filter((f) => has(q, f.code, f.definition))
  const deptRows = (depts.data ?? []).filter((d) => has(q, d.department, d.typical_complaints))
  const terms = (glossary.data?.entries ?? []).filter((g) => has(q, g.term, g.en, g[lang]))
  const missing = primer.error instanceof ApiError && primer.error.status === 503

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      <header className="flex flex-wrap items-center gap-3">
        <BookOpenText aria-hidden className="size-7 text-accent" />
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">{t('f.reference.title')}</h1>
        <label className="relative">
          <span className="sr-only">{t('f.reference.search')}</span>
          <Search aria-hidden className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('f.reference.search')} className="h-10 w-72 rounded-full border hairline bg-surface pl-9 pr-3 text-sm focus:border-accent focus:outline-none" />
        </label>
      </header>
      {missing && <p className="rounded-lg border border-l3/60 bg-l3/10 p-3 text-sm text-l3">{t('f.reference.needData')}</p>}

      {terms.length > 0 && (
        <section aria-labelledby="glossary" className="rounded-[14px] border hairline p-5">
          <h2 id="glossary" className="font-display text-xl font-semibold">{t('f.reference.glossary')}</h2>
          {lang !== 'en' && glossary.data?.needs_proofreading.includes(lang) && <p className="mt-1 text-xs text-l3">{t('f.reference.proofread')}</p>}
          <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[10rem_1fr]">
            {terms.map((g) => (
              <div key={g.term} className="contents">
                <dt className="font-medium">{g.term}</dt>
                <dd className="text-muted">{g[lang] || g.en}{lang !== 'en' && <span className="block text-xs">{g.en}</span>}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      <div className="space-y-4">
        <h2 className="text-xs font-medium uppercase tracking-wider text-muted">{t('f.reference.primer')}</h2>
        {sections.map((s) => <Section key={s.number} s={s} active={active} />)}
      </div>

      <section aria-labelledby="red-flags" className="space-y-2">
        <h2 id="red-flags" className="text-xs font-medium uppercase tracking-wider text-muted">{t('f.reference.redFlags', { n: flags.data?.length ?? 0 })}</h2>
        <ul className="divide-y rounded-[14px] border hairline">
          {flagRows.map((f) => (
            <li key={f.code} id={f.code} className={cn('scroll-mt-24 p-3 text-sm', active === f.code && 'bg-l1/10')}>
              <a href={`#${f.code}`} className="tabular font-medium text-l1">{f.code}</a>
              <p className="mt-1 text-muted">{f.definition}</p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="departments" className="space-y-2">
        <h2 id="departments" className="text-xs font-medium uppercase tracking-wider text-muted">{t('f.reference.departments')}</h2>
        <ul className="divide-y rounded-[14px] border hairline">
          {deptRows.map((d) => (
            <li key={d.department} className="p-3 text-sm">
              <span className="font-medium">{d.department}</span>
              <p className="mt-1 text-muted">{d.typical_complaints}</p>
            </li>
          ))}
        </ul>
      </section>
      {loaded && q && sections.length + flagRows.length + deptRows.length + terms.length === 0 && <p className="text-sm text-muted">{t('f.reference.noMatch', { q: query })}</p>}
    </div>
  )
}
