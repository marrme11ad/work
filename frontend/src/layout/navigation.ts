// Sidebar navigation for signed-in users; also the list of pages that need sign-in.
// `tab: true` puts the page in the phone's bottom tab bar; the others are under "More".
import { Boxes, Flag, ClipboardList, Factory, LayoutDashboard, MessageCircleQuestion, Radar, Settings, TrendingUp, type LucideIcon } from 'lucide-react'

// `group` puts the page under a heading in the sidebar; `color` tints its icon.
export const NAV: { route: string; label: string; short?: string; icon: LucideIcon; tab?: boolean; group: string; color: string }[] = [
  { route: 'dashboard', label: 'Dashboard', short: 'Home', icon: LayoutDashboard, tab: true, group: 'Overview', color: 'var(--accent)' },
  { route: 'inventory', label: 'Inventory', icon: Boxes, tab: true, group: 'Plan', color: 'var(--orange)' },
  { route: 'signals', label: 'Signals', icon: Radar, tab: true, group: 'Plan', color: 'var(--accent-3)' },
  { route: 'forecast', label: 'Forecasts', icon: TrendingUp, group: 'Plan', color: 'var(--pink)' },
  { route: 'suppliers', label: 'Suppliers', icon: Factory, group: 'Buy', color: 'var(--lime)' },
  { route: 'orders', label: 'Purchase orders', short: 'Orders', icon: ClipboardList, tab: true, group: 'Buy', color: 'var(--accent-2)' },
  { route: 'reports', label: 'Messages', icon: Flag, group: 'Help', color: 'var(--orange)' },
  { route: 'assistant', label: 'Assistant', icon: MessageCircleQuestion, group: 'Help', color: '#e09a00' },
  { route: 'settings', label: 'Settings', icon: Settings, group: 'Help', color: 'var(--muted)' },
]
