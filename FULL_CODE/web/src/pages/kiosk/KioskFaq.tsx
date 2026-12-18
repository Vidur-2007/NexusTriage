/** F47: the kiosk "Questions" screen: offline answers in the chosen language, read aloud when tapped. */
import { deptName } from '@/api/features/l2-departments'
import { ChevronDown, X } from 'lucide-react'
import { useState } from 'react'
import { ktr, useKioskFaq } from '@/api/features/l2-kiosk'
import { cn } from '@/lib/cn'
import type { Lang } from '@/store/ui'
import { speakPrompt } from './kioskHooks'

export function KioskFaq({ lang, speech, onClose }: { lang: Lang; speech: boolean; onClose: () => void }) {
  const faq = useKioskFaq()
  const [open, setOpen] = useState<string | null>(null)
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="kiosk-faq-title" className="fixed inset-0 z-40 flex flex-col overflow-y-auto bg-bg p-8 text-text">
      <div className="mb-6 flex items-center gap-4">
        <h1 id="kiosk-faq-title" className="mr-auto text-4xl font-semibold">{ktr(lang, 'f.kiosk.questions')}</h1>
        <button type="button" autoFocus onClick={onClose} className="flex items-center gap-2 rounded-xl border hairline px-5 py-3 text-xl">
          <X aria-hidden className="size-6" /> {ktr(lang, 'f.kiosk.closeQuestions')}
        </button>
      </div>
      <ul className="mx-auto w-full max-w-4xl space-y-3">
        {(faq.data?.items ?? []).map((it) => {
          const expanded = open === it.id
          return (
            <li key={it.id} className="rounded-2xl border-2 hairline bg-surface">
              <button
                type="button"
                aria-expanded={expanded}
                aria-controls={`faq-${it.id}`}
                onClick={() => {
                  setOpen(expanded ? null : it.id)
                  if (!expanded && speech) speakPrompt(lang, `${it.q[lang]}. ${it.a[lang]}`, `${it.q.en}. ${it.a.en}`)
                }}
                className="flex w-full items-center gap-3 p-5 text-left text-2xl font-semibold leading-snug"
              >
                <span className="flex-1">{it.q[lang]}</span>
                <ChevronDown aria-hidden className={cn('size-7 shrink-0 transition-transform', expanded && 'rotate-180')} />
              </button>
              {expanded && (
                <div id={`faq-${it.id}`} className="space-y-3 px-5 pb-5 text-xl leading-relaxed">
                  <p>{it.a[lang]}</p>
                  {it.departments.length > 0 && (
                    <table className="w-full text-lg">
                      <tbody>
                        {it.departments.map((d) => (
                          <tr key={d.department} className="border-t hairline">
                            <th scope="row" className="py-1.5 pr-3 text-left font-medium">{deptName(lang, d.department)}</th>
                            <td className="py-1.5 pr-3">{d.room}</td>
                            <td className="py-1.5">{d[lang]}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
