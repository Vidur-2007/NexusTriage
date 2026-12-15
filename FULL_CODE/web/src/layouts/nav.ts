import { Activity, BookOpen, ClipboardList, FileSpreadsheet, FlaskConical, Gavel, ListOrdered, ShieldCheck, Sparkles, type LucideIcon } from 'lucide-react'
import type { MessageKey } from '@/i18n'

export interface NavItem {
  to: string
  label: MessageKey
  icon: LucideIcon
  mobile?: boolean
}

export const NAV: NavItem[] = [
  { to: '/console', label: 'nav.console', icon: Activity, mobile: true },
  { to: '/queue', label: 'nav.queue', icon: ListOrdered, mobile: true },
  { to: '/rules', label: 'nav.rules', icon: Gavel, mobile: true },
  { to: '/safety', label: 'nav.safety', icon: ShieldCheck, mobile: true },
  { to: '/lab', label: 'nav.lab', icon: FlaskConical },
  { to: '/model-card', label: 'nav.modelCard', icon: BookOpen },
  { to: '/batch', label: 'nav.batch', icon: FileSpreadsheet },
  { to: '/audit', label: 'nav.audit', icon: ClipboardList, mobile: true },
  { to: '/', label: 'nav.landing', icon: Sparkles },
]
