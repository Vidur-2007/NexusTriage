/** F43 (L2): "Patient agreed to digital triage support" tick in the console form (recorded with the triage). */
import { useConsentTick } from '@/api/features/l2-consent'
import { useT } from '@/i18n'

export const order = 30

export default function L2ConsentTick() {
  const t = useT()
  const [given, setGiven] = useConsentTick()
  return (
    <label className="inline-flex items-center gap-1.5 rounded-full border hairline px-2.5 py-1 text-xs text-muted" title={t('f.consent.hint')}>
      <input type="checkbox" checked={given} onChange={(e) => setGiven(e.target.checked)} data-testid="l2-consent-tick" />
      {t('f.consent.tick')}
    </label>
  )
}
