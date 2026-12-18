/** Session flag so the landing intro plays once per browser session. */
const KEY = 'nexus-intro-seen'

export function introSeen(): boolean {
  try {
    return sessionStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

export function markIntroSeen(): void {
  try {
    sessionStorage.setItem(KEY, '1')
  } catch {
    // storage unavailable (private mode): the intro simply plays again next time
  }
}
