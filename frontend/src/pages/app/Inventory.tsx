// Inventory and reorder alerts for every product at every location.
import { useMemo, useState } from 'react'
import type { Rec, Status } from '../../api/types'
import { StatusBadge } from '../../components/Badges'
import ReportDialog from '../../components/ReportDialog'
import StockCell from '../../components/StockCell'
import { STATUS_LIST, statusLabel } from '../../utils/labels'
import { LinkRow } from '../../components/LinkRow'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useSort, type SortColumns } from '../../hooks/useSort'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { money } from '../../utils/format'
import { DASH, INFINITY } from '../../utils/symbols'

// Most urgent first when sorting by status
const URGENCY: Record<Status, number> = { stockout: 0, critical: 1, reorder: 2, on_order: 3, overstock: 4, ok: 5 }
const COLUMNS: SortColumns<Rec> = {
  status: r => URGENCY[r.status], product: r => r.name, location: r => r.location, on_hand: r => r.on_hand,
  on_order: r => r.on_order, demand: r => r.avg_daily_demand, cover: r => r.days_of_cover, safety: r => r.safety_stock,
  rop: r => r.reorder_point, qty: r => r.order_qty, value: r => r.order_value, runs_out: r => r.projected_stockout,
  supplier: r => r.supplier,
}

export default function Inventory() {
  const { user } = useApp()
  const { data, error, reload } = useApi<Rec[]>('/inventory')
  const { data: meta } = useApi<{ locations: { id: number; name: string }[]; categories: string[] }>('/meta')
  const [status, setStatus] = useState<Status | 'attention' | 'all'>('attention')
  const [location, setLocation] = useState('all')
  const [category, setCategory] = useState('all')
  const [q, setQ] = useState('')

  const rows = useMemo(() => (data ?? []).filter(r =>
    (status === 'all' || (status === 'attention' ? ['stockout', 'critical', 'reorder'].includes(r.status) : r.status === status))
    && (location === 'all' || String(r.location_id) === location)
    && (category === 'all' || r.category === category)
    && (!q || `${r.name} ${r.sku}`.toLowerCase().includes(q.toLowerCase()))), [data, status, location, category, q])

  const { sorted, th } = useSort(rows, COLUMNS)

  if (!data) return <Loading error={error} />
  const countFor = (s: Status) => data.filter(r => r.status === s).length

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Inventory & reorder alerts</h1>
          <p className="sub">
            Reorder points cover forecast demand over the best supplier's measured lead time, plus safety stock that targets a 95% chance of not running out before the next delivery.
            {can(user, 'editStock') && ' Click a number in “On hand” to correct it after a stock count.'}
          </p>
        </div>
      </div>

      <div className="toolbar">
        <div className="chips" role="group" aria-label="Filter by status">
          <button aria-pressed={status === 'attention'} className={`chip ${status === 'attention' ? 'active' : ''}`} onClick={() => setStatus('attention')}>
            Needs action ({data.filter(r => ['stockout', 'critical', 'reorder'].includes(r.status)).length})
          </button>
          {STATUS_LIST.map(s => (
            <button key={s} aria-pressed={status === s} className={`chip ${status === s ? 'active' : ''}`} onClick={() => setStatus(s)}>
              {statusLabel(s)} ({countFor(s)})
            </button>
          ))}
          <button aria-pressed={status === 'all'} className={`chip ${status === 'all' ? 'active' : ''}`} onClick={() => setStatus('all')}>All ({data.length})</button>
        </div>
      </div>
      <div className="toolbar">
        <input type="search" aria-label="Search product or SKU" placeholder="Search product or SKU" value={q} onChange={e => setQ(e.target.value)} />
        <select value={location} onChange={e => setLocation(e.target.value)} aria-label="Location">
          <option value="all">All locations</option>
          {meta?.locations.map(l => <option key={l.id} value={l.id}>{l.name}</option>)}
        </select>
        <select value={category} onChange={e => setCategory(e.target.value)} aria-label="Category">
          <option value="all">All categories</option>
          {meta?.categories.map(c => <option key={c}>{c}</option>)}
        </select>
        <span className="muted" role="status">{rows.length} rows &middot; click a column heading to sort</span>
        {can(user, 'createPO') && <a className="btn primary ml-auto" href="#/orders">Create purchase orders &rarr;</a>}
      </div>

      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              {th('status', 'Status')}{th('product', 'Product')}{th('location', 'Location')}{th('on_hand', 'On hand', true)}
              {th('on_order', 'On order', true)}{th('demand', 'Daily demand', true)}{th('cover', 'Days of cover', true)}
              {th('safety', 'Safety stock', true)}{th('rop', 'Reorder point', true)}{th('qty', 'Suggested qty', true)}
              {th('value', 'Order value', true)}{th('runs_out', 'Runs out')}{th('supplier', 'Supplier')}
            </tr>
          </thead>
          <tbody>
            {sorted.map(r => (
              <LinkRow key={`${r.product_id}-${r.location_id}`} href={`#/forecast/${r.product_id}`}>
                <td><StatusBadge status={r.status} /></td>
                <td><a href={`#/forecast/${r.product_id}`}>{r.name}</a><div className="muted">{r.sku} &middot; {r.category}</div>
                  {r.signal_notes.length > 0 && <div className="sig-note"><a href="#/signals">&#x25CE; Adjusted by signals</a>: {r.signal_notes.join('; ')}</div>}</td>
                <td className="whitespace-nowrap">{r.location}</td>
                <td className="num"><StockCell productId={r.product_id} locationId={r.location_id} value={r.on_hand}
                                               canEdit={can(user, 'editStock')} onSaved={reload} />
                  {!can(user, 'editStock') && <ReportDialog small buttonLabel="Report" productId={r.product_id} locationId={r.location_id}
                    subject={`${r.name} · ${r.location}`} onHand={r.on_hand} />}</td>
                <td className="num">{r.on_order || DASH}</td>
                <td className="num">{r.avg_daily_demand}</td>
                <td className="num">{r.days_of_cover ?? INFINITY}</td>
                <td className="num">{Math.round(r.safety_stock)}</td>
                <td className="num">{Math.round(r.reorder_point)}</td>
                <td className="num"><b>{r.order_qty || DASH}</b></td>
                <td className="num">{r.order_value ? money(r.order_value) : DASH}</td>
                <td className="whitespace-nowrap">{r.projected_stockout ?? DASH}</td>
                <td>{r.supplier}<div className="muted">{r.lead_days}d lead &middot; ${r.unit_cost.toFixed(2)}</div></td>
              </LinkRow>
            ))}
            {!rows.length && <tr><td colSpan={13} className="empty">Nothing matches these filters.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  )
}
