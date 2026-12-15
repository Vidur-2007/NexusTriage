/** "YYYY-MM-DD HH:MM:SS" in the browser's local time. Zoned ISO strings (audit: UTC "+00:00") are converted;
 *  naive ones (queue arrival_ts, already local) are shown as written. */
export function localStamp(iso: string): string {
  if (!/(Z|[+-]\d\d:\d\d)$/.test(iso)) return iso.replace('T', ' ').slice(0, 19)
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().replace('T', ' ').slice(0, 19)
}
