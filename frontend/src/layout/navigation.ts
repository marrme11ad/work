// Sidebar navigation for signed-in users; also the list of pages that need sign-in.
// `tab: true` puts the page in the phone's bottom tab bar; the others are under "More".
import { Boxes, ClipboardList, Factory, LayoutDashboard, MessageCircleQuestion, Radar, Settings, TrendingUp, type LucideIcon } from 'lucide-react'

export const NAV: { route: string; label: string; short?: string; icon: LucideIcon; tab?: boolean }[] = [
  { route: 'dashboard', label: 'Dashboard', short: 'Home', icon: LayoutDashboard, tab: true },
  { route: 'inventory', label: 'Inventory', icon: Boxes, tab: true },
  { route: 'signals', label: 'Signals', icon: Radar, tab: true },
  { route: 'forecast', label: 'Forecasts', icon: TrendingUp },
  { route: 'suppliers', label: 'Suppliers', icon: Factory },
  { route: 'orders', label: 'Purchase orders', short: 'Orders', icon: ClipboardList, tab: true },
  { route: 'assistant', label: 'Assistant', icon: MessageCircleQuestion },
  { route: 'settings', label: 'Settings', icon: Settings },
]
