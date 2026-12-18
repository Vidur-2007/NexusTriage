/** CSV export for the ops tables (F45): RFC 4180 quoting, plus a guard against spreadsheet formulas. */
export type CsvRow = Record<string, string | number | boolean | null | undefined>

const cell = (v: CsvRow[string]) => {
  if (v == null) return ''
  let s = String(v)
  // A text cell starting with = + - @ (or a tab/CR) is run as a formula by spreadsheets: keep it text.
  if (typeof v === 'string' && /^[=+\-@\t\r]/.test(s)) s = `'${s}`
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export function toCsv(rows: CsvRow[]): string {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))]
  return [cols.map(cell).join(','), ...rows.map((r) => cols.map((c) => cell(r[c])).join(','))].join('\r\n') + '\r\n'
}

export function downloadCsv(name: string, rows: CsvRow[]) {
  const url = URL.createObjectURL(new Blob(['﻿', toCsv(rows)], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = name.endsWith('.csv') ? name : `${name}.csv`
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
