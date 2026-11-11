// Sidebar navigation for signed-in users; also the list of pages that need sign-in.
import { ICON } from '../utils/symbols'

export const NAV = [
  { route: 'dashboard', label: 'Dashboard', icon: ICON.dashboard },
  { route: 'inventory', label: 'Inventory', icon: ICON.inventory },
  { route: 'signals', label: 'Signals', icon: ICON.signals },
  { route: 'forecast', label: 'Forecasts', icon: ICON.forecasts },
  { route: 'suppliers', label: 'Suppliers', icon: ICON.suppliers },
  { route: 'orders', label: 'Purchase orders', icon: ICON.orders },
  { route: 'assistant', label: 'Assistant', icon: '?' },
  { route: 'settings', label: 'Settings', icon: ICON.settings },
]
