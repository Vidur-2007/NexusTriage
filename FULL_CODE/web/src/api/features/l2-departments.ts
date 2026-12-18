/** Department names in en/hi/te for L2 pages (the API keeps the English names; unknown names show as they are). */
import messages from '@/i18n/features/l2-departments.json'
import type { Lang } from '@/store/ui'

type Key = keyof (typeof messages)['en']
const slug = (name: string) => name.toLowerCase().replace(/[^a-z]+/g, '_').replace(/^_|_$/g, '')

export function deptName(lang: Lang, name: string): string {
  const key = `f.departments.${slug(name)}` as Key
  return (messages[lang] as Partial<Record<Key, string>>)[key] ?? name
}
