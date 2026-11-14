// Supplier scorecards and supplier detail.
import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'
import type { Supplier } from '../../api/types'
import { ChartFrame } from '../../components/ChartFrame'
import { SCORE_WEIGHTS } from '../public/home/scoreWeights'
import { ScoreDonut } from '../public/home/Visuals'
import { PoBadge } from '../../components/Badges'
import { tone } from '../../lib/utils'
import { LinkRow } from '../../components/LinkRow'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { money, pct, shortDate } from '../../utils/format'
import { DASH, DOT } from '../../utils/symbols'

interface SupplierDetail extends Supplier {
  products: { id: number; sku: string; name: string; category: string; unit_cost: number }[]
  orders_history: { id: number; status: string; ordered_date: string | null; expected_date: string | null; received_date: string | null }[]
}

function ScoreBar({ score }: { score: number }) {
  return <><span className="score-bar" aria-hidden="true"><span style={{ width: `${score}%` }} /></span><b>{score}</b><span className="sr-only"> out of 100</span></>
}

function Detail({ id }: { id: number }) {
  const { data, error } = useApi<SupplierDetail>(`/suppliers/${id}`)
  if (!data) return <Loading error={error} />
  return (
    <>
      <div className="page-head">
        <div>
          <a className="btn small" href="#/suppliers">&larr; All suppliers</a>
          <h1 style={{ marginTop: 10 }}>{data.name}</h1>
          <p className="sub">{data.country} &middot; {data.contact_email} &middot; Minimum order {money(data.min_order_value)}</p>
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

function LeadTimeChart({ suppliers }: { suppliers: Supplier[] }) {
  const points = suppliers.map(s => ({ name: s.name, quoted: s.quoted_lead_days, actual: s.actual_lead_days, score: s.score }))
  const max = Math.ceil(Math.max(5, ...points.flatMap(p => [p.quoted, p.actual])) * 1.15)
  const color = (score: number) => (score >= 85 ? 'var(--lime)' : score >= 70 ? 'var(--accent)' : score >= 55 ? 'var(--orange)' : 'var(--critical)')
  return (
    <ChartFrame
      summary={`Scatter chart of quoted against actual lead time for ${points.length} suppliers. ${points.filter(p => p.actual > p.quoted).length} deliver later than quoted.`}
      table={<table><thead><tr><th>Supplier</th><th className="num">Quoted</th><th className="num">Actual</th><th className="num">Score</th></tr></thead>
        <tbody>{points.map(p => <tr key={p.name}><td>{p.name}</td><td className="num">{p.quoted} d</td><td className="num">{p.actual} d</td><td className="num">{p.score}</td></tr>)}</tbody></table>}>
      <ResponsiveContainer width="100%" height={260}>
        <ScatterChart margin={{ top: 10, right: 16, bottom: 18, left: 0 }}>
          <CartesianGrid stroke="var(--grid)" />
          <XAxis type="number" dataKey="quoted" name="Quoted" unit=" d" domain={[0, max]} tick={{ fill: 'var(--muted)', fontSize: 11 }} stroke="var(--axis)"
                 label={{ value: 'Quoted lead time (days)', position: 'insideBottom', offset: -10, fill: 'var(--muted)', fontSize: 11 }} />
          <YAxis type="number" dataKey="actual" name="Actual" unit=" d" domain={[0, max]} tick={{ fill: 'var(--muted)', fontSize: 11 }} stroke="var(--axis)" width={48} />
          <ZAxis type="number" dataKey="score" range={[60, 420]} />
          <ReferenceLine segment={[{ x: 0, y: 0 }, { x: max, y: max }]} stroke="var(--text)" strokeOpacity={0.3} strokeDasharray="5 5" />
          <Tooltip cursor={{ strokeDasharray: '3 3' }} content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as (typeof points)[number] | undefined
            return p ? <div className="tooltip"><div className="t-head">{p.name}</div>
              <div className="t-row">Quoted {p.quoted} d &middot; actual <b>{p.actual} d</b></div><div className="t-row">Score <b>{p.score}</b></div></div> : null
          }} />
          <Scatter data={points} shape={(props: { cx?: number; cy?: number; size?: number; payload?: { score: number } }) => (
            <circle cx={props.cx} cy={props.cy} r={Math.sqrt((props.size ?? 100) / Math.PI)} fill={color(props.payload?.score ?? 0)} fillOpacity={0.8}
                    stroke="#fff" strokeWidth={2} />
          )} />
        </ScatterChart>
      </ResponsiveContainer>
    </ChartFrame>
  )
}

export default function Suppliers({ supplierId }: { supplierId: number | null }) {
  const { data, error } = useApi<Supplier[]>('/suppliers')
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
          <p className="hint !mt-0">Each dot is a supplier. Above the dashed line means deliveries take longer than quoted; bigger dots score higher.</p>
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
          <thead><tr><th>Supplier</th><th>Score</th><th className="num">On-time</th><th className="num">Fill rate</th>
            <th className="num">Quality</th><th className="num">Lead (actual / quoted)</th><th className="num">Cost index</th>
            <th className="num">Products</th><th>Risks</th></tr></thead>
          <tbody>
            {data.map(s => (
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
