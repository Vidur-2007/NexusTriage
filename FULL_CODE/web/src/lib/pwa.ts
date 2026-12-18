import { USE_MOCKS } from '@/api/client'

/**
 * Offline shell (Part D spec Wave 3). Production builds against the real API register /sw.js, which caches
 * the app shell so the console still opens with no network; /api is never cached. Dev and mock builds skip
 * it: the dev server serves unbundled modules, and MSW's worker owns the same scope.
 */
export function registerServiceWorker(): void {
  if (!import.meta.env.PROD || USE_MOCKS || !('serviceWorker' in navigator)) return
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch((error: unknown) => {
      console.warn('Offline shell not installed:', error)
    })
  })
}
