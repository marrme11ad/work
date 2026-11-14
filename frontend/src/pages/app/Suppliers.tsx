// Supplier scorecards and supplier detail.
import type { Supplier } from '../../api/types'
import { api } from '../../api/client'
import { ChartFrame } from '../../components/ChartFrame'
import EditDialog from '../../components/EditDialog'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { SCORE_WEIGHTS } from '../public/home/scoreWeights'
import { ScoreDonut } from '../public/home/Visuals'
import { PoBadge } from '../../components/Badges'
import { tone } from '../../lib/utils'
import { LinkRow } from '../../components/LinkRow'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useSort, type SortColumns } from '../../hooks/useSort'
import { money, pct, shortDate } from '../../utils/format'
import { DASH, DOT, MINUS } from '../../utils/symbols'

interface SupplierDetail extends Supplier {
  products: { id: number; sku: string; name: string; category: string; unit_cost: number }[]
  orders_history: { id: number; status: string; ordered_date: string | null; expected_date: string | null; received_date: string | null }[]
}

function ScoreBar({ score }: { score: number }) {
  return <><span className="score-bar" aria-hidden="true"><span style={{ width: `${score}%` }} /></span><b>{score}</b><span className="sr-only"> out of 100</span></>
}

function Detail({ id }: { id: number }) {
  const { user } = useApp()
  const { data, error, reload } = useApi<SupplierDetail>(`/suppliers/${id}`)
  if (!data) return <Loading error={error} />
  return (
    <>
      <div className="page-head">
        <div>
          <a className="btn small" href="#/suppliers">&larr; All suppliers</a>
          <h1 style={{ marginTop: 10 }}>{data.name}</h1>
          <p className="sub">{data.country} &middot; {data.contact_email || 'no contact email'} &middot; Promises delivery in {data.quoted_lead_days} days &middot; Minimum order {money(data.min_order_value)}</p>
          {can(user, 'editData') && (
            <div className="toolbar !mt-3 !mb-0">
              <EditDialog title="Edit supplier" buttonLabel="Edit supplier"
                initial={{ name: data.name, country: data.country, contact_email: data.contact_email ?? '',
                  quoted_lead_days: String(data.quoted_lead_days), min_order_value: String(data.min_order_value) }}
                fields={[
                  { key: 'name', label: 'Name' },
                  { key: 'country', label: 'Country' },
                  { key: 'contact_email', label: 'Contact email', type: 'email', hint: 'Optional.' },
                  { key: 'quoted_lead_days', label: 'Promised lead time (days)', type: 'number', min: 0, step: '1',
                    hint: 'Used until enough received orders show the real lead time.' },
                  { key: 'min_order_value', label: 'Minimum order value ($)', type: 'number', min: 0, step: '0.01' },
                ]}
                onSave={async v => {
                  await api.patch(`/suppliers/${id}`, {
                    ...(v.name !== undefined && { name: v.name }), ...(v.country !== undefined && { country: v.country }),
                    ...(v.contact_email !== undefined && { contact_email: v.contact_email }),
                    ...(v.quoted_lead_days !== undefined && { quoted_lead_days: Number(v.quoted_lead_days) }),
                    ...(v.min_order_value !== undefined && { min_order_value: Number(v.min_order_value) }),
                  })
                  reload()
                }} />
            </div>
          )}
        </div>
      </div>
      <div className="grid kpis">
        <div className="card kpi"><div className="label">Overall score</div><div className="value">{data.score}/100</div></div>
        <div className="card kpi"><div className="label">On-time delivery</div><div className="value">{pct(data.on_time_rate)}</div>
          <div className="hint">Average delay {data.avg_delay_days?.toFixed(1) ?? DASH} days</div></div>
        <div className="card kpi"><div className="label">Lead time (actual vs quoted)</div><div className="value">{data.actual_lead_days} d</div>
          <div className="hint">Quoted {data.quoted_lead_days} d</div></div>
        <div className="card kpi"><div className="label">Fill rate &middot; quality</div><div className="value">{pct(data.fill_rate)} &middot; {pct(data.quality_rate)}</div></div>
        <div className="card kpi"><div className="label">Cost index</div><div className="value">{data.cost_index.toFixed(2)}</div>
          <div className="hint">1.00 = cheapest available</div></div>
      </div>
      {data.risks.length > 0 && (
        <div className="card" style={{ marginBottom: 16 }}>
          <h2>Risk flags</h2>
          {data.risks.map(r => <div key={r} className="t-row" style={{ marginBottom: 4 }}>
            <span className="badge" style={tone('var(--critical)')}><span className="dot" aria-hidden="true">!</span>{r}</span></div>)}
        </div>
      )}
      <div className="grid two-col">
        <div className="card table-wrap">
          <h2>Products supplied ({data.products.length})</h2>
          <table><thead><tr><th>Product</th><th>Category</th><th className="num">Unit cost</th></tr></thead>
            <tbody>{data.products.map(p => (
              <LinkRow key={p.id} href={`#/forecast/${p.id}`}>
                <td><a href={`#/forecast/${p.id}`}>{p.name}</a> <span className="muted">{p.sku}</span></td><td>{p.category}</td><td className="num">${p.unit_cost.toFixed(2)}</td>
              </LinkRow>))}</tbody></table>
        </div>
        <div className="card table-wrap">
          <h2>Order history</h2>
          <table><thead><tr><th>PO</th><th>Status</th><th>Expected</th><th>Received</th></tr></thead>
            <tbody>{data.orders_history.map(o => {
              const late = o.received_date && o.expected_date && o.received_date > o.expected_date
              return (
                <tr key={o.id}><td>PO-{o.id}</td><td><PoBadge status={o.status} /></td>
                  <td>{o.expected_date ? shortDate(o.expected_date) : DASH}</td>
                  <td>{o.received_date ? shortDate(o.received_date) : DASH}{late && <span className="muted"> (late)</span>}</td></tr>)
            })}</tbody></table>
        </div>
      </div>
    </>
  )
}

/** Promised vs real lead time, one row per supplier: an open dot at the quoted days, a filled dot at the
 *  measured days, joined by a bar that is red when deliveries take longer than promised and green when shorter.
 *  Worst delays first. */
function LeadTimeChart({ suppliers }: { suppliers: Supplier[] }) {
  const rows = [...suppliers].sort((a, b) => (b.actual_lead_days - b.quoted_lead_days) - (a.actual_lead_days - a.quoted_lead_days))
  const max = Math.max(5, ...rows.flatMap(s => [s.quoted_lead_days, s.actual_lead_days]))
  const step = max > 40 ? 10 : 5
  const top = Math.ceil(max / step) * step
  const at = (days: number) => `${(days / top) * 100}%`
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step)
  const late = rows.filter(s => s.actual_lead_days - s.quoted_lead_days > 0.5).length
  return (
    <ChartFrame
      summary={`Quoted and actual lead time for ${rows.length} suppliers; ${late} take longer than they quote.`}
      table={<table><thead><tr><th>Supplier</th><th className="num">Quoted</th><th className="num">Actual</th><th className="num">Difference</th></tr></thead>
        <tbody>{rows.map(s => <tr key={s.id}><td>{s.name}</td><td className="num">{s.quoted_lead_days} d</td><td className="num">{s.actual_lead_days} d</td>
          <td className="num">{(s.actual_lead_days - s.quoted_lead_days).toFixed(1)} d</td></tr>)}</tbody></table>}>
      <div className="lead-chart">
        <div className="lead-legend" aria-hidden="true">
          <span><i className="dot quoted" />Promised</span>
          <span><i className="dot actual" />Real (measured)</span>
          <span><i className="bar late" />Later than promised</span>
          <span><i className="bar early" />Faster than promised</span>
        </div>
        <ul>
          {rows.map(s => {
            const diff = s.actual_lead_days - s.quoted_lead_days
            const kind = diff > 0.5 ? 'late' : diff < -0.5 ? 'early' : 'same'
            const lo = Math.min(s.quoted_lead_days, s.actual_lead_days), hi = Math.max(s.quoted_lead_days, s.actual_lead_days)
            return (
              <li key={s.id}>
                <a href={`#/suppliers/${s.id}`} className="name">{s.name}</a>
                <span className="track">
                  {ticks.map(t => <span key={t} className="grid-line" style={{ left: at(t) }} />)}
                  <span className={`span ${kind}`} style={{ left: at(lo), width: `calc(${at(hi)} - ${at(lo)})` }} />
                  <span className="dot quoted" style={{ left: at(s.quoted_lead_days) }} title={`Promised ${s.quoted_lead_days} days`} />
                  <span className={`dot actual ${kind}`} style={{ left: at(s.actual_lead_days) }} title={`Real ${s.actual_lead_days} days`} />
                </span>
                <span className={`delta mono ${kind}`}>
                  {kind === 'same' ? 'on promise' : `${diff > 0 ? '+' : MINUS}${Math.abs(diff).toFixed(1)} d`}
                </span>
              </li>
            )
          })}
        </ul>
        <div className="lead-axis" aria-hidden="true">
          <span />
          <span className="ticks">{ticks.map(t => <i key={t} style={{ left: at(t) }}>{t} d</i>)}</span>
          <span />
        </div>
      </div>
    </ChartFrame>
  )
}

const SUPPLIER_COLUMNS: SortColumns<Supplier> = {
  name: s => s.name, score: s => s.score, on_time: s => s.on_time_rate, fill: s => s.fill_rate, quality: s => s.quality_rate,
  lead: s => s.actual_lead_days, cost: s => s.cost_index, products: s => s.products_supplied, risks: s => s.risks.length,
}

export default function Suppliers({ supplierId }: { supplierId: number | null }) {
  const { data, error } = useApi<Supplier[]>('/suppliers')
  const { sorted, th } = useSort(data ?? [], SUPPLIER_COLUMNS, { key: 'score', dir: 'desc' })
  if (supplierId) return <Detail id={supplierId} />
  if (!data) return <Loading error={error} />
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Supplier performance</h1>
          <p className="sub">Scored from a year of purchase orders: on-time 35%, fill rate 20%, quality 20%, cost 15%, lead time 10%.</p>
        </div>
      </div>
      <div className="mb-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className="card xl:col-span-2">
          <h2>Promised vs real lead time</h2>
          <p className="hint !mt-0">How many days each supplier promises to deliver in, and how long their deliveries really took. Biggest delays at the top; click a name for details.</p>
          <LeadTimeChart suppliers={data} />
        </div>
        <div className="card">
          <h2>How the score is built</h2>
          <div className="flex flex-wrap items-center gap-4">
            <ScoreDonut score={Math.round(data.reduce((n, s) => n + s.score, 0) / Math.max(1, data.length))} size={130} />
            <ul className="legend-list min-w-[150px]">
              {SCORE_WEIGHTS.map(w => <li key={w.label}><i style={{ background: w.color }} />{w.label}<b className="mono">{w.weight}%</b></li>)}
            </ul>
          </div>
          <p className="hint !mb-0">The middle shows the average score across your {data.length} suppliers.</p>
        </div>
      </div>
      <div className="card table-wrap" style={{ padding: 0 }}>
        <table>
          <thead><tr>{th('name', 'Supplier')}{th('score', 'Score', true)}{th('on_time', 'On-time', true)}{th('fill', 'Fill rate', true)}
            {th('quality', 'Quality', true)}{th('lead', 'Lead (actual / quoted)', true)}{th('cost', 'Cost index', true)}
            {th('products', 'Products', true)}{th('risks', 'Risks', true)}</tr></thead>
          <tbody>
            {sorted.map(s => (
              <LinkRow key={s.id} href={`#/suppliers/${s.id}`}>
                <td><a href={`#/suppliers/${s.id}`}><b>{s.name}</b></a><div className="muted">{s.country}</div></td>
                <td style={{ whiteSpace: 'nowrap' }}><ScoreBar score={s.score} /></td>
                <td className="num">{pct(s.on_time_rate)}</td>
                <td className="num">{pct(s.fill_rate)}</td>
                <td className="num">{s.quality_rate == null ? 'n/a' : `${(s.quality_rate * 100).toFixed(1)}%`}</td>
                <td className="num">{s.actual_lead_days} / {s.quoted_lead_days} d</td>
                <td className="num">{s.cost_index.toFixed(2)}</td>
                <td className="num">{s.products_supplied}</td>
                <td className="risk">{s.risks.length ? s.risks.join(` ${DOT} `) : <span className="muted">None</span>}</td>
              </LinkRow>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
