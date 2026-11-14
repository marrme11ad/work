// Number and date formatting used across the app.
import type { Site } from '../api/types'
import { LOCALE } from '../i18n'

export const money = (v: number) =>
  v.toLocaleString(LOCALE, { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })

export const compactMoney = (v: number) =>
  v >= 1e6 ? `$${(v / 1e6).toFixed(2)}M` : v >= 1e3 ? `$${(v / 1e3).toFixed(0)}K` : money(v)

export const pct = (v: number | null | undefined) => (v == null ? 'n/a' : `${Math.round(v * 100)}%`)

export const shortDate = (iso: string) =>
  new Date(iso + 'T00:00:00').toLocaleDateString(LOCALE, { month: 'short', day: 'numeric' })

/** A plan price in the site's billing currency, e.g. "$149". */
export const planPrice = (site: Site, v: number) =>
  v.toLocaleString(LOCALE, { style: 'currency', currency: site.billing.currency, maximumFractionDigits: 0 })
