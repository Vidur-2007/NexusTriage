import { useEffect } from 'react'
import { Outlet, ScrollRestoration } from 'react-router'
import { Toaster } from 'sonner'
import { PaletteHost } from '@/components/PaletteHost'
import { useUi } from '@/store/ui'
import { RouteWipe } from './RouteWipe'

export function RootLayout() {
  const theme = useUi((s) => s.theme)
  const lang = useUi((s) => s.lang)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    document.documentElement.lang = lang
  }, [theme, lang])
  return (
    <>
      <Outlet />
      <RouteWipe />
      <PaletteHost />
      <Toaster theme={theme} position="bottom-right" richColors closeButton mobileOffset={{ bottom: 72 }} />
      <ScrollRestoration />
    </>
  )
}
