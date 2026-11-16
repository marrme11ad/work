// Labels, colours and icons for stock statuses and signal types.
import type { SignalKind, Status } from '../api/types'
import { ICON } from './symbols'

import type { ReportCategory } from '../api/types'

export const CATEGORY_LABEL: Record<ReportCategory, string> = {
  shortage: 'Shortage', damage: 'Damage or defect', delay: 'Delay', price: 'Wrong price', other: 'Other',
}

// Urgency runs terracotta, ember, ochre; stock already on order is kraft, overstock is stone, healthy is the accent.
export const STATUS: Record<Status, { label: string; color: string; icon: string }> = {
  stockout: { label: 'Stockout', color: 'var(--critical)', icon: ICON.cross },
  critical: { label: 'Critical', color: 'var(--serious)', icon: '!' },
  reorder: { label: 'Reorder', color: 'var(--warning)', icon: ICON.refresh },
  on_order: { label: 'Covered by PO', color: 'var(--transit)', icon: ICON.arrowRight },
  overstock: { label: 'Overstock', color: 'var(--neutral)', icon: ICON.triangleUp },
  ok: { label: 'Healthy', color: 'var(--good)', icon: ICON.check },
}

export const STATUS_LIST = Object.keys(STATUS) as Status[]

export const statusLabel = (s: Status) => STATUS[s].label

export const KIND_LABEL: Record<SignalKind, string> = {
  news: 'News', weather: 'Weather', holiday: 'Holidays', fx: 'Exchange rates', fuel: 'Fuel prices',
}
