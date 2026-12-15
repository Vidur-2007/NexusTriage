import { Link } from 'react-router'
import { useT } from '@/i18n'

export function Component() {
  const t = useT()
  return (
    <section className="grid min-h-[50vh] place-items-center text-center">
      <div>
        <p className="tabular text-sm text-muted">404</p>
        <h1 className="mt-2 font-display text-display-md font-semibold">{t('notFound.title')}</h1>
        <Link to="/console" className="mt-6 inline-block text-accent underline-offset-4 hover:underline">{t('notFound.back')}</Link>
      </div>
    </section>
  )
}
