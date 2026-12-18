import {
  Activity,
  Ambulance,
  BookOpen,
  BookOpenText,
  ClipboardCheck,
  ClipboardList,
  Columns2,
  FileSpreadsheet,
  FlaskConical,
  Gavel,
  LayoutDashboard,
  ListOrdered,
  Radar,
  Send,
  ServerCog,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Sparkles,
  Stethoscope,
  TrendingUp,
  Waypoints,
  type LucideIcon,
} from 'lucide-react'
import type { MessageKey } from '@/i18n'

/** Sidebar groups (docs/specs/features/00-OVERALL-SPEC.md Section 4.2). */
export type NavGroup = 'clinical' | 'flow' | 'operations' | 'governance'

export const NAV_GROUPS: { id: NavGroup; label: MessageKey }[] = [
  { id: 'clinical', label: 'nav.group.clinical' },
  { id: 'flow', label: 'nav.group.flow' },
  { id: 'operations', label: 'nav.group.operations' },
  { id: 'governance', label: 'nav.group.governance' },
]

export interface NavItem {
  to: string
  label: MessageKey
  icon: LucideIcon
  /** Sidebar group; the story link has none. */
  group?: NavGroup
  mobile?: boolean
}

export const NAV: NavItem[] = [
  { to: '/console', label: 'nav.console', icon: Activity, group: 'clinical', mobile: true },
  { to: '/emergencies', label: 'nav.emergencies', icon: Siren, group: 'clinical' },
  { to: '/reference', label: 'nav.reference', icon: BookOpenText, group: 'clinical' },
  { to: '/prealert', label: 'nav.prealert', icon: Ambulance, group: 'clinical' },
  { to: '/rules', label: 'nav.rules', icon: Gavel, group: 'clinical', mobile: true },
  { to: '/queue', label: 'nav.queue', icon: ListOrdered, group: 'flow', mobile: true },
  { to: '/doctor', label: 'nav.doctor', icon: Stethoscope, group: 'flow' },
  { to: '/referrals', label: 'nav.referrals', icon: Send, group: 'flow' },
  { to: '/tasks', label: 'nav.tasks', icon: ClipboardCheck, group: 'flow' },
  { to: '/ops', label: 'nav.ops', icon: LayoutDashboard, group: 'operations' },
  { to: '/forecast', label: 'nav.forecast', icon: TrendingUp, group: 'operations' },
  { to: '/twin', label: 'nav.twin', icon: Waypoints, group: 'operations' },
  { to: '/replay-compare', label: 'nav.replayCompare', icon: Columns2, group: 'operations' },
  { to: '/batch', label: 'nav.batch', icon: FileSpreadsheet, group: 'operations' },
  { to: '/safety', label: 'nav.safety', icon: ShieldCheck, group: 'governance', mobile: true },
  { to: '/monitor', label: 'nav.monitor', icon: Radar, group: 'governance' },
  { to: '/safety-board', label: 'nav.safetyBoard', icon: ShieldAlert, group: 'governance' },
  { to: '/lab', label: 'nav.lab', icon: FlaskConical, group: 'governance' },
  { to: '/model-card', label: 'nav.modelCard', icon: BookOpen, group: 'governance' },
  { to: '/audit', label: 'nav.audit', icon: ClipboardList, group: 'governance', mobile: true },
  { to: '/system', label: 'nav.system', icon: ServerCog, group: 'governance' },
  { to: '/', label: 'nav.landing', icon: Sparkles },
]
