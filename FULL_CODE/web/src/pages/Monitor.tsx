/** Model monitor (L3): F24 input drift vs the holdout, F15 staff vs AI, F37 data quality of the pack. */
import { useState } from 'react'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { DataQualityTab } from './monitor/DataQualityTab'
import { ModelTab } from './monitor/ModelTab'
import { StaffTab } from './monitor/StaffTab'

const TABS = ['model', 'staff', 'quality'] as const
type Tab = (typeof TABS)[number]

export function Component() {
  const t = useT()
  const [tab, setTab] = useState<Tab>('model')
  return (
    <div className="mx-auto max-w-[1440px] space-y-5">
      <header>
        <h1 className="font-display text-3xl font-semibold tracking-tight">{t('f.monitor.title')}</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">{t('f.monitor.subtitle')}</p>
      </header>
      <div role="tablist" aria-label={t('f.monitor.title')} className="flex gap-1 border-b hairline">
        {TABS.map((k) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)} className={cn('-mb-px border-b-2 px-3 py-2 text-sm', tab === k ? 'border-accent text-text' : 'border-transparent text-muted hover:text-text')}>
            {t(`f.monitor.tab.${k}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel">{tab === 'model' ? <ModelTab /> : tab === 'staff' ? <StaffTab /> : <DataQualityTab />}</div>
    </div>
  )
}
