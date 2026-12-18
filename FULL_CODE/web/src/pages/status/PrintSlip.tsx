/**
 * F50 thermal token: `/status/<token>?print=1` lays out a 58 mm slip (token in large type, date and time,
 * a QR code to the phone status page, "you will be called" in Telugu, Hindi and English) and opens the
 * print dialog once the QR code is drawn. No complaint or level, ever.
 */
import { useEffect, useState } from 'react'
import { statusUrl, str } from '@/api/features/l2-status'
import { QrCode } from './QrCode'

const PRINT_CSS = `@page { size: 58mm auto; margin: 2mm; }
@media print { html, body { background: #fff !important; } .no-print { display: none !important; } }`

export function PrintSlip({ token, date, auto }: { token: number; date: string; auto: boolean }) {
  const [now] = useState(() => new Date())
  const url = statusUrl(token)
  useEffect(() => {
    if (!auto) return
    const id = window.setTimeout(() => window.print(), 600) // after the QR image has rendered
    return () => window.clearTimeout(id)
  }, [auto])
  return (
    <div className="mx-auto w-[58mm] bg-white p-[2mm] text-center font-sans text-black" data-testid="print-slip">
      <style>{PRINT_CSS}</style>
      <p className="text-[9pt] font-semibold">{str('en', 'f.status.title')}</p>
      <p className="my-[1mm] text-[40pt] font-black leading-none tabular-nums">{token}</p>
      <p className="text-[8pt]">{date} · {now.toTimeString().slice(0, 5)}</p>
      <QrCode url={url} size={140} label={str('en', 'f.status.printScan')} className="mx-auto my-[2mm] h-[32mm] w-[32mm]" />
      <p className="text-[7pt]">{str('en', 'f.status.printScan')}</p>
      {(['te', 'hi', 'en'] as const).map((l) => (
        <p key={l} lang={l} className="mt-[1mm] text-[8.5pt] font-semibold leading-snug">{str(l, 'f.status.willBeCalled')}</p>
      ))}
      <button type="button" onClick={() => window.print()} className="no-print mt-4 rounded border border-black px-3 py-1 text-sm">{str('en', 'f.status.print')}</button>
    </div>
  )
}
