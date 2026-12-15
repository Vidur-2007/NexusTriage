import { localStamp } from './time'

test('naive timestamps pass through', () => {
  expect(localStamp('2026-08-25T08:05:00')).toBe('2026-08-25 08:05:00')
})
test('zoned timestamps convert to local time', () => {
  const d = new Date('2026-12-15T17:29:16+00:00')
  const pad = (n: number) => String(n).padStart(2, '0')
  const want = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  expect(localStamp('2026-12-15T17:29:16.798437+00:00')).toBe(want)
})
