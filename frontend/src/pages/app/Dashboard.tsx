// Dashboard: key figures, revenue trend and forecast, stock status and urgent alerts.
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Rec, SignalsOverview, Status } from '../../api/types'
import { SeverityBadge, StatusBadge } from '../../components/Badges'
import { KIND_LABEL, STATUS_LIST } from '../../utils/labels'
import { ChartFrame } from '../../components/ChartFrame'
import { LinkRow } from '../../components/LinkRow'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useThemeColors } from '../../hooks/useThemeColors'
import { useApp } from '../../state/appContext'
import { compactMoney, money, pct, shortDate } from '../../utils/format'
import { DASH } from '../../utils/symbols'

interface Dash {
  as_of: string
  kpis: {
    inventory_value: number; revenue_last_30: number; revenue_next_30: number; stockouts: number; at_risk: number
    overstock: number; open_po_value: number; open_pos: number; overdue_pos: number; supplier_on_time: number | null
    suggested_order_value: number
  }
  status_counts: Partial<Record<Status, number>>
  revenue_series: { week: string; actual: number | null; forecast: number | null }[]
  alerts: Rec[]
}

type RevenuePoint = { week: string; actual: number | null; forecast: number | null }

function RevenueTooltip({ active, payload, label }: { active?: boolean; payload?: { payload: RevenuePoint }[]; label?: string }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  const isForecast = p.actual == null
  return (
    <div className="tooltip">
      <div className="t-head">Week of {shortDate(label ?? '')}</div>
      <div className="t-row">{isForecast ? 'Forecast' : 'Actual'}: <b>{money((isForecast ? p.forecast : p.actual) ?? 0)}</b></div>
    </div>
  )
}

export default function Dashboard() {
  const { go } = useApp()
  const { data, error } = useApi<Dash>('/dashboard')
  const { data: sig } = useApi<SignalsOverview>('/signals?status=open')
  const c = useThemeColors()
  if (!data) return <Loading error={error} />
  const k = data.kpis
  const growth = k.revenue_last_30 ? k.revenue_next_30 / k.revenue_last_30 - 1 : 0
  // bridge the forecast line to the last actual point so the two segments connect
  const series = data.revenue_series.map((p, i, arr) =>
    p.actual != null && arr[i + 1]?.actual == null ? { ...p, forecast: p.actual } : p)

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <p className="sub">Stock health across all your locations</p>
        </div>
        <button className="btn primary" onClick={() => go('orders')}>
          Review {compactMoney(k.suggested_order_value)} of suggested orders
        </button>
      </div>

      <div className="grid kpis">
        <div className="card kpi">
          <div className="label">Revenue forecast, next 30 days</div>
          <div className="value">{compactMoney(k.revenue_next_30)}</div>
          <div className="hint">{growth >= 0 ? '+' : ''}{(growth * 100).toFixed(0)}% vs last 30 days</div>
        </div>
        <a className="card kpi link-card" href="#/inventory">
          <div className="label">Items needing action</div>
          <div className="value">{k.stockouts + k.at_risk}</div>
          <div className="hint">{k.stockouts} out of stock &middot; {k.at_risk} at risk</div>
        </a>
        <div className="card kpi">
          <div className="label">Inventory value (at cost)</div>
          <div className="value">{compactMoney(k.inventory_value)}</div>
          <div className="hint">{k.overstock} overstocked item-locations</div>
        </div>
        <a className="card kpi link-card" href="#/orders">
          <div className="label">Open purchase orders</div>
          <div className="value">{k.open_pos}</div>
          <div className="hint">{compactMoney(k.open_po_value)} &middot; {k.overdue_pos} overdue</div>
        </a>
        <a className="card kpi link-card" href="#/suppliers">
          <div className="label">Supplier on-time rate</div>
          <div className="value">{pct(k.supplier_on_time)}</div>
          <div className="hint">Average across all suppliers</div>
        </a>
      </div>

      <div className="grid two-col" style={{ marginBottom: 16 }}>
        <div className="card">
          <h2>Weekly revenue: last 26 weeks and 8-week forecast</h2>
          <div className="chart-legend">
            <span><i className="swatch" style={{ background: c.series1 }} />Actual</span>
            <span><i className="swatch dashed" style={{ borderColor: c.series2 }} />Forecast</span>
          </div>
          <ChartFrame
            summary={`Line chart of weekly revenue. Actual revenue over the last 26 weeks went from ${compactMoney(data.revenue_series.find(p => p.actual != null)?.actual ?? 0)} to ${compactMoney([...data.revenue_series].reverse().find(p => p.actual != null)?.actual ?? 0)} per week; the forecast for the next 8 weeks ends at ${compactMoney(data.revenue_series[data.revenue_series.length - 1].forecast ?? 0)} per week.`}
            table={<table><thead><tr><th>Week of</th><th className="num">Actual</th><th className="num">Forecast</th></tr></thead>
              <tbody>{data.revenue_series.map(p => <tr key={p.week}><td>{shortDate(p.week)}</td>
                <td className="num">{p.actual != null ? money(p.actual) : DASH}</td><td className="num">{p.forecast != null ? money(p.forecast) : DASH}</td></tr>)}</tbody></table>}>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={series} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
              <CartesianGrid stroke={c.grid} vertical={false} />
              <XAxis dataKey="week" tickFormatter={shortDate} tick={{ fill: c.muted, fontSize: 11 }}
                     stroke={c.axis} minTickGap={40} />
              <YAxis tickFormatter={compactMoney} tick={{ fill: c.muted, fontSize: 11 }} axisLine={false}
                     tickLine={false} width={56} />
              <Tooltip content={<RevenueTooltip />} cursor={{ stroke: c.axis }} />
              <Line dataKey="actual" stroke={c.series1} strokeWidth={2} dot={false}
                    activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} connectNulls={false} />
              <Line dataKey="forecast" stroke={c.series2} strokeWidth={2} strokeDasharray="5 4" dot={false}
                    activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} />
            </LineChart>
          </ResponsiveContainer>
          </ChartFrame>
        </div>

        <div className="card">
          <h2>Stock status by item-location</h2>
          <table>
            <tbody>
              {STATUS_LIST.map(s => (
                <tr key={s}>
                  <td><a href="#/inventory" className="plain"><StatusBadge status={s} /></a></td>
                  <td className="num">{data.status_counts[s] ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {sig && (
        <div className="card" style={{ marginBottom: 16 }}>
          <h2>Market & location signals</h2>
          {sig.signals.filter(s => s.severity !== 'low').length === 0
            ? <p className="muted" style={{ margin: 0 }}>No medium or high priority signals right now. <a href="#/signals">See all signals</a></p>
            : <>
                <ul className="signal-list">
                  {sig.signals.filter(s => s.severity !== 'low').slice(0, 4).map(s => (
                    <li key={s.id}><SeverityBadge severity={s.severity} /> <span className="tag">{KIND_LABEL[s.kind]}</span> <a href="#/signals">{s.title}</a></li>
                  ))}
                </ul>
                <a href="#/signals">Review signals and suggested changes &rarr;</a>
              </>}
        </div>
      )}

      <div className="card">
        <h2>Most urgent alerts</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Status</th><th>Product</th><th>Location</th><th className="num">On hand</th>
                <th className="num">Days left</th><th className="num">Daily demand</th>
                <th className="num">Suggested order</th><th>Best supplier</th>
              </tr>
            </thead>
            <tbody>
              {data.alerts.map(r => (
                <LinkRow key={`${r.product_id}-${r.location_id}`} href={`#/forecast/${r.product_id}`}>
                  <td><StatusBadge status={r.status} /></td>
                  <td><a href={`#/forecast/${r.product_id}`}>{r.name}</a> <span className="muted">{r.sku}</span></td>
                  <td>{r.location}</td>
                  <td className="num">{r.on_hand}</td>
                  <td className="num">{r.days_of_cover ?? DASH}</td>
                  <td className="num">{r.avg_daily_demand}</td>
                  <td className="num">{r.order_qty || DASH}</td>
                  <td>{r.supplier} <span className="muted">({r.lead_days}d)</span></td>
                </LinkRow>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}
