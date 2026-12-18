/** A QR code image for a URL (the `qrcode` package, drawn locally: nothing is sent anywhere). */
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { cn } from '@/lib/cn'

export function QrCode({ url, size = 160, label, className }: { url: string; size?: number; label: string; className?: string }) {
  const [src, setSrc] = useState('')
  useEffect(() => {
    let live = true
    QRCode.toDataURL(url, { margin: 1, width: size * 2, errorCorrectionLevel: 'M' })
      .then((data) => live && setSrc(data))
      .catch(() => live && setSrc(''))
    return () => {
      live = false
    }
  }, [url, size])
  if (!src) return <div style={{ width: size, height: size }} className={cn('rounded bg-white/10', className)} aria-hidden />
  return <img src={src} width={size} height={size} alt={label} title={url} data-url={url} className={cn('rounded bg-white', className)} />
}
