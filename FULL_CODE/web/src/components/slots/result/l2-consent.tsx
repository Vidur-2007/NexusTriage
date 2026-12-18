/** F43 (L2): records the console consent tick for the triaged visit (stored and audited), then resets it. */
import { useEffect, useRef, useState } from 'react'
import { getConsent, setConsent, useRecordConsent } from '@/api/features/l2-consent'
import type { TriageResult } from '@/api/types'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 1

export default function L2ConsentRecord({ result }: { result: TriageResult }) {
  const t = useT()
  const role = useUi((s) => s.role)
  const record = useRecordConsent()
  const done = useRef<string | null>(null)
  const [answer, setAnswer] = useState<boolean | null>(null)
  useEffect(() => {
    if (done.current === result.visit_id) return
    done.current = result.visit_id
    const given = getConsent()
    record.mutate({ visit_id: result.visit_id, given, role }, { onSuccess: (r) => setAnswer(r.given) })
    setConsent(false) // the next patient starts unticked
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per triaged visit
  }, [result.visit_id])
  if (record.isError) return <p className="text-xs text-l2">{t('f.consent.failed')}</p>
  if (answer === null) return null
  return <p className="text-xs text-muted" data-testid="l2-consent-recorded">{t('f.consent.recorded', { answer: t(answer ? 'f.consent.yes' : 'f.consent.no') })}</p>
}
