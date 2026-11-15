// Purchase orders: suggested orders, drafts and open orders.
import { useState } from 'react'
import ReportDialog from '../../components/ReportDialog'
import { api } from '../../api/client'
import type { PO, Suggestion } from '../../api/types'
import { PoBadge, StatusBadge } from '../../components/Badges'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { money, shortDate } from '../../utils/format'
import { DASH, DOT } from '../../utils/symbols'

const URGENCY = ['Stockout', 'Critical', 'Reorder', 'Covered', 'Overstock', 'Routine']

export default function PurchaseOrders({ onChange }: { onChange: () => void }) {
  const { user } = useApp()
  const canCreate = can(user, 'createPO')
  const sug = useApi<Suggestion[]>('/purchase-orders/suggested')
  const pos = useApi<PO[]>('/purchase-orders?status=draft,ordered')
  const meta = useApi<{ as_of: string }>('/meta')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [open, setOpen] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)

  const refresh = () => { sug.reload(); pos.reload(); onChange() }
  const run = async (fn: () => Promise<unknown>, done: string) => {
    setBusy(true); setMsg(null)
    try { await fn(); setMsg(done); refresh() } catch (e) { setMsg((e as Error).message) } finally { setBusy(false) }
  }

  if (!sug.data || !pos.data) return <Loading error={sug.error || pos.error} />
  const toggle = (k: string) => setSelected(s => {
    const n = new Set(s)
    if (n.has(k)) n.delete(k)
    else n.add(k)
    return n
  })
  const allKeys = sug.data.map(s => s.key)
  const selTotal = sug.data.filter(s => selected.has(s.key)).reduce((a, s) => a + s.total, 0)
  const today = meta.data?.as_of ?? ''

  const create = () => run(async () => {
    await api.post('/purchase-orders/from-suggestions', { keys: [...selected] })
    setSelected(new Set())
  }, `Created ${selected.size} draft PO(s). Review them below and place them with the supplier.`)

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Purchase orders</h1>
          <p className="sub">Reorder recommendations are grouped into one suggested PO per supplier and destination, most urgent first. Review every line before placing an order.</p>
        </div>
      </div>
      <div role="status" aria-live="polite">{msg && <div className="notice" style={{ marginBottom: 16 }}>{msg}</div>}</div>
      {!canCreate && <div className="notice" role="note" style={{ marginBottom: 16 }}>Your role can view orders. Ask a manager or admin to create or place orders, or use Report to tell them about a problem.</div>}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="toolbar" style={{ justifyContent: 'space-between' }}>
          <h2 style={{ margin: 0 }}>Suggested orders ({sug.data.length})</h2>
          {canCreate && <div className="toolbar" style={{ margin: 0 }}>
            <button className="btn" onClick={() => setSelected(selected.size === allKeys.length ? new Set() : new Set(allKeys))}>
              {selected.size === allKeys.length && allKeys.length ? 'Clear selection' : 'Select all'}
            </button>
            <button className="btn primary" disabled={!selected.size || busy} onClick={create}>
              Create {selected.size || ''} draft PO{selected.size === 1 ? '' : 's'}{selected.size ? ` (${money(selTotal)})` : ''}
            </button>
          </div>}
        </div>
        {!sug.data.length && <div className="empty">No reorders needed. Everything is above its reorder point.</div>}
        {sug.data.map(s => (
          <div className="suggestion" key={s.key}>
            <div className="suggestion-head">
              {canCreate && <input type="checkbox" checked={selected.has(s.key)} onChange={() => toggle(s.key)} aria-label={`Select ${s.supplier} to ${s.location}`} />}
              <div style={{ flex: 1, minWidth: 200 }}>
                <div className="title">{s.supplier} &rarr; {s.location}</div>
                <div className="muted">{s.lines.length} line(s) &middot; most urgent: {URGENCY[s.urgency]}
                  {s.below_minimum && ` ${DOT} below the ${money(s.min_order_value)} minimum order`}</div>
              </div>
              <b>{money(s.total)}</b>
              <button className="btn small" aria-expanded={open === s.key} aria-controls={`lines-${s.key}`}
                      onClick={() => setOpen(open === s.key ? null : s.key)}>{open === s.key ? 'Hide lines' : 'Show lines'}<span className="sr-only"> for {s.supplier} to {s.location}</span></button>
            </div>
            {open === s.key && (
              <div className="table-wrap" id={`lines-${s.key}`}>
                <table>
                  <thead><tr><th>Product</th><th>Status</th><th className="num">Days of cover</th><th className="num">Qty</th><th className="num">Unit cost</th><th className="num">Line total</th></tr></thead>
                  <tbody>{s.lines.map(l => (
                    <tr key={l.product_id}><td>{l.name} <span className="muted">{l.sku}</span></td><td><StatusBadge status={l.status} /></td>
                      <td className="num">{l.days_of_cover ?? DASH}</td><td className="num">{l.qty}</td>
                      <td className="num">${l.unit_cost.toFixed(2)}</td><td className="num">{money(l.qty * l.unit_cost)}</td></tr>))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="card table-wrap">
        <h2>Open & draft orders ({pos.data.length})</h2>
        <table>
          <thead><tr><th>PO</th><th>Status</th><th>Supplier</th><th>Deliver to</th><th className="num">Lines</th>
            <th className="num">Value</th><th>Expected</th><th>Note</th><th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>
            {pos.data.map(p => {
              const overdue = p.status === 'ordered' && p.expected_date && p.expected_date < today
              return (
                <tr key={p.id}>
                  <td>PO-{p.id}</td>
                  <td><PoBadge status={overdue ? 'overdue' : p.status} /></td>
                  <td>{p.supplier}</td><td>{p.location}</td>
                  <td className="num">{p.line_count}</td><td className="num">{money(p.value)}</td>
                  <td>{p.expected_date ? shortDate(p.expected_date) : DASH}</td>
                  <td className="muted">{p.note ?? ''}</td>
                  <td style={{ whiteSpace: 'nowrap' }}>
                    {!canCreate && <ReportDialog small buttonLabel="Report" poId={p.id} subject={`PO-${p.id} · ${p.supplier}`} />}
                    {p.status === 'draft' && canCreate && <button className="btn small primary" disabled={busy}
                      onClick={() => run(() => api.post(`/purchase-orders/${p.id}/place`), `PO-${p.id} placed with ${p.supplier}.`)}>Place order</button>}
                    {p.status === 'ordered' && can(user, 'receivePO') && <button className="btn small" disabled={busy}
                      onClick={() => run(() => api.post(`/purchase-orders/${p.id}/receive`), `PO-${p.id} received. Inventory updated.`)}>Mark received</button>}
                    {' '}{canCreate && <button className="btn small" disabled={busy}
                      onClick={() => confirm(`Cancel PO-${p.id}?`) && run(() => api.post(`/purchase-orders/${p.id}/cancel`), `PO-${p.id} cancelled.`)}>Cancel<span className="sr-only"> PO-{p.id}</span></button>}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}
