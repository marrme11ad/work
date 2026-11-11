// Labels, colours and icons for stock statuses and signal types.
import type { SignalKind, Status } from '../api/types'
import { ICON } from './symbols'

// `ink` keeps the icon glyph legible on light status colours (white on yellow/orange fails contrast)
export const STATUS: Record<Status, { label: string; color: string; icon: string; ink?: string }> = {
  stockout: { label: 'Stockout', color: 'var(--critical)', icon: ICON.cross },
  critical: { label: 'Critical', color: 'var(--critical)', icon: '!' },
  reorder: { label: 'Reorder', color: 'var(--serious)', icon: ICON.refresh, ink: '#0b0b0b' },
  on_order: { label: 'Covered by PO', color: 'var(--neutral)', icon: ICON.arrowRight },
  overstock: { label: 'Overstock', color: 'var(--warning)', icon: ICON.triangleUp, ink: '#0b0b0b' },
  ok: { label: 'Healthy', color: 'var(--good)', icon: ICON.check },
}

export const STATUS_LIST = Object.keys(STATUS) as Status[]

export const statusLabel = (s: Status) => STATUS[s].label

export const KIND_LABEL: Record<SignalKind, string> = {
  news: 'News', weather: 'Weather', holiday: 'Holidays', fx: 'Exchange rates', fuel: 'Fuel prices',
}
