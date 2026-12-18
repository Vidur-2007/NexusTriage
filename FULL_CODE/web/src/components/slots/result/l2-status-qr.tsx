/**
 * F30 (L2): a QR code on the console result card for the patient's phone, opening `/status/<token>` on
 * VITE_PUBLIC_URL (the laptop's LAN address in the demo). The status page has no complaint or level.
 */
import { QrCode as QrIcon } from 'lucide-react'
import { statusUrl } from '@/api/features/l2-status'
import { useTokenFor } from '@/api/features/l2-tokens'
import type { TriageResult } from '@/api/types'
import { useT } from '@/i18n'
import { QrCode } from '@/pages/status/QrCode'

export const order = 45

export default function L2StatusQr({ result }: { result: TriageResult }) {
  const t = useT()
  const token = useTokenFor(result.visit_id)
  if (!token) return null
  const url = statusUrl(token.token)
  return (
    <div className="flex items-center gap-3 text-sm" data-testid="l2-status-qr">
      <QrCode url={url} size={88} label={t('f.status.qrStaff', { token: token.token })} />
      <div className="min-w-0">
        <p className="flex items-center gap-1.5 font-medium"><QrIcon aria-hidden className="size-4 text-accent" />{t('f.status.qrStaff', { token: token.token })}</p>
        <p className="text-xs text-muted">{t('f.status.qrStaffHint')}</p>
        <a href={url} target="_blank" rel="noreferrer" className="break-all text-xs text-accent underline">{url}</a>
      </div>
    </div>
  )
}
