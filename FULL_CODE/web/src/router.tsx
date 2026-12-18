import { createBrowserRouter } from 'react-router'
import { AppLayout } from './layouts/AppLayout'
import { RootLayout } from './layouts/RootLayout'

/** Every page is its own lazy chunk; the 3D scene is only ever imported by Landing. */
export const router = createBrowserRouter([
  {
    Component: RootLayout,
    children: [
      {
        // Lazy: Lenis smooth scroll is only for the story, never on the app pages.
        lazy: async () => ({ Component: (await import('./layouts/StoryLayout')).StoryLayout }),
        children: [{ index: true, lazy: () => import('./pages/Landing') }],
      },
      {
        Component: AppLayout,
        children: [
          { path: 'console', lazy: () => import('./pages/Console') },
          { path: 'queue', lazy: () => import('./pages/Queue') },
          { path: 'safety', lazy: () => import('./pages/Safety') },
          { path: 'rules', lazy: () => import('./pages/Rules') },
          { path: 'lab', lazy: () => import('./pages/Lab') },
          { path: 'model-card', lazy: () => import('./pages/ModelCard') },
          { path: 'batch', lazy: () => import('./pages/Batch') },
          { path: 'audit', lazy: () => import('./pages/Audit') },
          // Feature packs (docs/specs/features/00-OVERALL-SPEC.md Section 4.2): L1
          { path: 'emergencies', lazy: () => import('./pages/Emergencies') },
          { path: 'reference', lazy: () => import('./pages/Reference') },
          { path: 'prealert', lazy: () => import('./pages/Prealert') },
          // L2
          { path: 'doctor', lazy: () => import('./pages/Doctor') },
          { path: 'referrals', lazy: () => import('./pages/Referrals') },
          { path: 'tasks', lazy: () => import('./pages/Tasks') },
          // L3
          { path: 'ops', lazy: () => import('./pages/Ops') },
          { path: 'forecast', lazy: () => import('./pages/Forecast') },
          { path: 'twin', lazy: () => import('./pages/Twin') },
          { path: 'replay-compare', lazy: () => import('./pages/ReplayCompare') },
          { path: 'monitor', lazy: () => import('./pages/Monitor') },
          { path: 'safety-board', lazy: () => import('./pages/SafetyBoard') },
          { path: 'system', lazy: () => import('./pages/System') },
          { path: '*', lazy: () => import('./pages/NotFound') },
        ],
      },
      // Full-screen feature pages, outside the app shell (L2): waiting-area display, kiosk, sign-in, patient status.
      { path: 'display', lazy: () => import('./pages/Display') },
      { path: 'kiosk', lazy: () => import('./pages/Kiosk') },
      { path: 'login', lazy: () => import('./pages/Login') },
      { path: 'status/:token', lazy: () => import('./pages/Status') },
    ],
  },
])
