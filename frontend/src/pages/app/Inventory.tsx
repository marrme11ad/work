// Inventory and reorder alerts for every product at every location.
import { useMemo, useState } from 'react'
import type { Rec, Status } from '../../api/types'
import { StatusBadge } from '../../components/Badges'
import { STATUS_LIST, statusLabel } from '../../utils/labels'
import { LinkRow } from '../../components/LinkRow'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { money } from '../../utils/format'
import { DASH, INFINITY } from '../../utils/symbols'

export default function Inventory() {
  const { user } = useApp()
  const { data, error } = useApi<Rec[]>('/inventory')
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

  if (!data) return <Loading error={error} />
  const countFor = (s: Status) => data.filter(r => r.status === s).length

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Inventory & reorder alerts</h1>
          <p className="sub">
            Reorder points cover forecast demand over the best supplier's measured lead time, plus safety stock that targets a 95% chance of not running out before the next delivery.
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
        <span className="muted" role="status">{rows.length} rows</span>
        {can(user, 'createPO') && <a className="btn primary" style={{ marginLeft: 'auto' }} href="#/orders">Create purchase orders &rarr;</a>}
      </div>

      <div className="card table-wrap" style={{ padding: 0 }}>
        <table>
          <thead>
            <tr>
              <th>Status</th><th>Product</th><th>Location</th><th className="num">On hand</th>
              <th className="num">On order</th><th className="num">Daily demand</th><th className="num">Days of cover</th>
              <th className="num">Safety stock</th><th className="num">Reorder point</th><th className="num">Suggested qty</th>
              <th className="num">Order value</th><th>Runs out</th><th>Supplier</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <LinkRow key={`${r.product_id}-${r.location_id}`} href={`#/forecast/${r.product_id}`}>
                <td><StatusBadge status={r.status} /></td>
                <td><a href={`#/forecast/${r.product_id}`}>{r.name}</a><div className="muted">{r.sku} &middot; {r.category}</div>
                  {r.signal_notes.length > 0 && <div className="sig-note"><a href="#/signals">&#x25CE; Adjusted by signals</a>: {r.signal_notes.join('; ')}</div>}</td>
                <td>{r.location}</td>
                <td className="num">{r.on_hand.toLocaleString()}</td>
                <td className="num">{r.on_order || DASH}</td>
                <td className="num">{r.avg_daily_demand}</td>
                <td className="num">{r.days_of_cover ?? INFINITY}</td>
                <td className="num">{Math.round(r.safety_stock)}</td>
                <td className="num">{Math.round(r.reorder_point)}</td>
                <td className="num"><b>{r.order_qty || DASH}</b></td>
                <td className="num">{r.order_value ? money(r.order_value) : DASH}</td>
                <td>{r.projected_stockout ?? DASH}</td>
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
