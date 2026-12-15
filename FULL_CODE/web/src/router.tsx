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
          { path: '*', lazy: () => import('./pages/NotFound') },
        ],
      },
    ],
  },
])
