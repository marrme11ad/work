// Sidebar navigation for signed-in users; also the list of pages that need sign-in.
// `tab: true` puts the page in the phone's bottom tab bar; the others are under "More".
import { Boxes, Flag, ClipboardList, Factory, LayoutDashboard, MessageCircleQuestion, Radar, Settings, TrendingUp, type LucideIcon } from 'lucide-react'

// `group` puts the page under a heading in the sidebar.
export const NAV: { route: string; label: string; short?: string; icon: LucideIcon; tab?: boolean; group: string }[] = [
  { route: 'dashboard', label: 'Dashboard', short: 'Home', icon: LayoutDashboard, tab: true, group: 'Overview' },
  { route: 'inventory', label: 'Inventory', icon: Boxes, tab: true, group: 'Plan' },
  { route: 'signals', label: 'Signals', icon: Radar, tab: true, group: 'Plan' },
  { route: 'forecast', label: 'Forecasts', icon: TrendingUp, group: 'Plan' },
  { route: 'suppliers', label: 'Suppliers', icon: Factory, group: 'Buy' },
  { route: 'orders', label: 'Purchase orders', short: 'Orders', icon: ClipboardList, tab: true, group: 'Buy' },
  { route: 'reports', label: 'Messages', icon: Flag, group: 'Help' },
  { route: 'assistant', label: 'Assistant', icon: MessageCircleQuestion, group: 'Help' },
  { route: 'settings', label: 'Settings', icon: Settings, group: 'Help' },
]
