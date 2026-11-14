// Dashboard: a strip of key figures, then "needs you today" next to the revenue chart, then stock status
// across all item-locations and the most urgent alerts.
import { AlertTriangle, ArrowRight, Boxes, FileUp, MessageCircleQuestion, CircleCheck, ClipboardList, Clock, PackageX, Radar, ShoppingCart, TrendingDown, TrendingUp, Truck, Wallet, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Area, CartesianGrid, Cell, ComposedChart, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Rec, SignalsOverview, Status } from '../../api/types'
import { SeverityBadge, StatusBadge } from '../../components/Badges'
import { ChartFrame } from '../../components/ChartFrame'
import { CountUp } from '../../components/CountUp'
import { LinkRow } from '../../components/LinkRow'
import { Loading } from '../../components/Loading'
import { Card, CardDescription, CardHeader, CardTitle } from '../../components/ui/card'
import { useApi } from '../../hooks/useApi'
import { useSort, type SortColumns } from '../../hooks/useSort'
import { tone as toneVar } from '../../lib/utils'
import { useThemeColors } from '../../hooks/useThemeColors'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { compactMoney, money, pct, shortDate } from '../../utils/format'
import { KIND_LABEL, STATUS, STATUS_LIST } from '../../utils/labels'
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

function Kpi({ icon: Icon, tone, label, value, format, hint, href }:
  { icon: LucideIcon; tone: string; label: string; value: number; format?: (n: number) => string; hint: ReactNode; href?: string }) {
  const body = (
    <>
      <div className="kpi-icon" style={toneVar(tone)}><Icon aria-hidden="true" /></div>
      <div className="label">{label}</div>
      <div className="value"><CountUp value={value} format={format} /></div>
      <div className="hint">{hint}</div>
    </>
  )
  return href ? <a className="card kpi link-card" href={href} style={toneVar(tone)}>{body}</a> : <div className="card kpi" style={toneVar(tone)}>{body}</div>
}

/** One line of the "needs you today" list. */
function Action({ icon: Icon, tone, href, title, detail }: { icon: LucideIcon; tone: string; href: string; title: ReactNode; detail?: ReactNode }) {
  return (
    <li className="m-0">
      <a href={href} className="group flex items-center gap-3 rounded-xl px-2 py-2.5 text-foreground no-underline transition-colors hover:bg-muted">
        <span className="kpi-icon !m-0 !h-9 !w-9 flex-none" style={toneVar(tone)}><Icon aria-hidden="true" /></span>
        <span className="min-w-0 flex-1">
          <span className="block font-semibold leading-snug">{title}</span>
          {detail && <span className="block truncate text-[12.5px] text-muted-foreground">{detail}</span>}
        </span>
        <ArrowRight aria-hidden="true" className="h-4 w-4 flex-none text-muted-foreground transition-transform group-hover:translate-x-0.5" />
      </a>
    </li>
  )
}

const ALERT_COLUMNS: SortColumns<Rec> = {
  status: r => ({ stockout: 0, critical: 1, reorder: 2, on_order: 3, overstock: 4, ok: 5 } as const)[r.status], product: r => r.name,
  location: r => r.location, on_hand: r => r.on_hand, days: r => r.days_of_cover, demand: r => r.avg_daily_demand,
  qty: r => r.order_qty, supplier: r => r.supplier,
}

function greeting() {
  const h = new Date().getHours()
  return h < 5 ? 'Working late' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

export default function Dashboard() {
  const { go, user } = useApp()
  const { data, error } = useApi<Dash>('/dashboard')
  const { data: sig } = useApi<SignalsOverview>('/signals?status=open')
  const c = useThemeColors()
  const { sorted: alerts, th } = useSort(data?.alerts ?? [], ALERT_COLUMNS)
  if (!data) return <Loading error={error} />
  const k = data.kpis
  const growth = k.revenue_last_30 ? k.revenue_next_30 / k.revenue_last_30 - 1 : 0
  // bridge the forecast line to the last actual point so the two segments connect
  const series = data.revenue_series.map((p, i, arr) =>
    p.actual != null && arr[i + 1]?.actual == null ? { ...p, forecast: p.actual } : p)
  const important = sig?.signals.filter(s => s.severity !== 'low') ?? []
  const totalItems = STATUS_LIST.reduce((n, s) => n + (data.status_counts[s] ?? 0), 0)
  const actionCount = (k.stockouts > 0 ? 1 : 0) + (k.at_risk > 0 ? 1 : 0) + (k.overdue_pos > 0 ? 1 : 0) + (k.suggested_order_value > 0 ? 1 : 0) + Math.min(3, important.length)

  return (
    <>
      <div className="page-head hello">
        <div>
          <p className="eyebrow !mb-2">Dashboard &middot; data as of {shortDate(data.as_of)}</p>
          <h1>{greeting()}{user?.name ? `, ${user.name.split(' ')[0]}` : ''}</h1>
          <p className="sub">
            {actionCount
              ? <>You have <b className="text-foreground">{`${actionCount} thing${actionCount === 1 ? '' : 's'}`}</b> to look at today. Here&rsquo;s your stock health across every location.</>
              : <>Nothing urgent today. Here&rsquo;s your stock health across every location.</>}
          </p>
        </div>
        <div className="toolbar !mb-0">
          {k.suggested_order_value > 0 && (
            <button className="btn primary" onClick={() => go('orders')}>
              <ShoppingCart aria-hidden="true" />Review {compactMoney(k.suggested_order_value)} of orders
            </button>
          )}
          <button className="btn" onClick={() => go('assistant')}><MessageCircleQuestion aria-hidden="true" />Ask a question</button>
          {user && can(user, 'importData') && <button className="btn" onClick={() => go('settings/import')}><FileUp aria-hidden="true" />Import data</button>}
        </div>
      </div>

      {/* On wide screens the key figures and the two cards below share one five-column grid, so their edges line up */}
      <div className="grid kpis xl:grid-cols-5">
        <Kpi icon={growth >= 0 ? TrendingUp : TrendingDown} tone="var(--pink)" label="Revenue forecast, next 30 days"
             value={k.revenue_next_30} format={compactMoney}
             hint={<span className={growth >= 0 ? 'text-[var(--good-text)] font-semibold' : 'text-critical font-semibold'}>{growth >= 0 ? '+' : ''}{(growth * 100).toFixed(0)}% <span className="font-normal text-muted-foreground">vs last 30 days</span></span>} />
        <Kpi icon={AlertTriangle} tone="var(--critical)" label="Items needing action" value={k.stockouts + k.at_risk} href="#/inventory"
             hint={<>{k.stockouts} out of stock &middot; {k.at_risk} at risk</>} />
        <Kpi icon={Wallet} tone="var(--accent)" label="Inventory value (at cost)" value={k.inventory_value} format={compactMoney}
             hint={<>{k.overstock} overstocked item-locations</>} />
        <Kpi icon={ClipboardList} tone="var(--accent-3)" label="Open purchase orders" value={k.open_pos} href="#/orders"
             hint={<>{compactMoney(k.open_po_value)} &middot; {k.overdue_pos} overdue</>} />
        <Kpi icon={Truck} tone="var(--lime)" label="Supplier on-time rate" value={(k.supplier_on_time ?? 0) * 100} href="#/suppliers"
             format={n => (k.supplier_on_time == null ? pct(null) : `${Math.round(n)}%`)} hint="Average across all suppliers" />
      </div>

      <div className="mb-4 grid grid-cols-1 gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-2">
          <CardHeader className="mb-2">
            <div>
              <CardTitle>Needs you today</CardTitle>
              <CardDescription>{actionCount ? `${actionCount} things to look at` : 'Nothing urgent'}</CardDescription>
            </div>
          </CardHeader>
          {actionCount === 0 ? (
            <div className="flex flex-col items-center gap-2 py-8 text-center text-muted-foreground">
              <CircleCheck aria-hidden="true" className="h-8 w-8 text-good" />
              <span>All clear: nothing is out of stock, at risk or overdue.</span>
            </div>
          ) : (
            <ul className="m-0 list-none p-0">
              {k.stockouts > 0 && <Action icon={PackageX} tone="var(--critical)" href="#/inventory"
                title={`${k.stockouts} item-location${k.stockouts === 1 ? ' is' : 's are'} out of stock`} detail="Reorder now to stop losing sales" />}
              {k.at_risk > 0 && <Action icon={AlertTriangle} tone="var(--serious)" href="#/inventory"
                title={`${k.at_risk} at risk of running out`} detail="Below their reorder point" />}
              {k.overdue_pos > 0 && <Action icon={Clock} tone="var(--warning)" href="#/orders"
                title={`${k.overdue_pos} purchase order${k.overdue_pos === 1 ? ' is' : 's are'} overdue`} detail="Past the expected delivery date" />}
              {k.suggested_order_value > 0 && <Action icon={ShoppingCart} tone="var(--accent-2)" href="#/orders"
                title={`${compactMoney(k.suggested_order_value)} of suggested orders`} detail="Grouped by supplier and destination" />}
              {important.slice(0, 3).map(s => (
                <Action key={s.id} icon={Radar} tone={s.severity === 'high' ? 'var(--critical)' : 'var(--serious)'} href="#/signals"
                  title={s.title} detail={<>{KIND_LABEL[s.kind]} signal &middot; {s.severity === 'high' ? 'High' : 'Medium'} priority</>} />
              ))}
            </ul>
          )}
        </Card>

        <Card className="xl:col-span-3">
          <CardHeader className="mb-2 flex-wrap">
            <div>
              <CardTitle>Weekly revenue</CardTitle>
              <CardDescription>Last 26 weeks and an 8-week forecast</CardDescription>
            </div>
            <div className="chart-legend !mb-0">
              <span><i className="swatch" style={{ background: c.series1 }} />Actual</span>
              <span><i className="swatch dashed" style={{ borderColor: c.series2 }} />Forecast</span>
            </div>
          </CardHeader>
          <ChartFrame
            summary={`Line chart of weekly revenue. Actual revenue over the last 26 weeks went from ${compactMoney(data.revenue_series.find(p => p.actual != null)?.actual ?? 0)} to ${compactMoney([...data.revenue_series].reverse().find(p => p.actual != null)?.actual ?? 0)} per week; the forecast for the next 8 weeks ends at ${compactMoney(data.revenue_series[data.revenue_series.length - 1].forecast ?? 0)} per week.`}
            table={<table><thead><tr><th>Week of</th><th className="num">Actual</th><th className="num">Forecast</th></tr></thead>
              <tbody>{data.revenue_series.map(p => <tr key={p.week}><td>{shortDate(p.week)}</td>
                <td className="num">{p.actual != null ? money(p.actual) : DASH}</td><td className="num">{p.forecast != null ? money(p.forecast) : DASH}</td></tr>)}</tbody></table>}>
            <ResponsiveContainer width="100%" height={280}>
              <ComposedChart data={series} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={c.grid} vertical={false} />
                <XAxis dataKey="week" tickFormatter={shortDate} tick={{ fill: c.muted, fontSize: 11 }} stroke={c.axis} tickLine={false} minTickGap={40} />
                <YAxis tickFormatter={compactMoney} tick={{ fill: c.muted, fontSize: 11 }} axisLine={false} tickLine={false} width={56} />
                <Tooltip content={<RevenueTooltip />} cursor={{ stroke: c.axis }} />
                <Area dataKey="actual" stroke={c.series1} strokeWidth={2.25} fill={c.series1} fillOpacity={0.12} dot={false}
                      activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} connectNulls={false} />
                <Line dataKey="forecast" stroke={c.series2} strokeWidth={2.25} strokeDasharray="5 4" dot={false}
                      activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </ChartFrame>
        </Card>
      </div>

      <Card className="mb-4">
        <CardHeader className="mb-3">
          <div>
            <CardTitle><Boxes aria-hidden="true" className="h-4 w-4 text-muted-foreground" />Stock status by item-location</CardTitle>
            <CardDescription>{totalItems.toLocaleString()} item-locations</CardDescription>
          </div>
          <a href="#/inventory" className="btn small">Open inventory<ArrowRight aria-hidden="true" /></a>
        </CardHeader>
        <div className="status-split">
          <div className="status-donut" role="img"
               aria-label={`Stock status: ${STATUS_LIST.map(s => `${data.status_counts[s] ?? 0} ${STATUS[s].label.toLowerCase()}`).join(', ')}`}>
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={STATUS_LIST.map(s => ({ name: STATUS[s].label, value: data.status_counts[s] ?? 0, color: STATUS[s].color }))}
                     dataKey="value" innerRadius={62} outerRadius={92} paddingAngle={2} cornerRadius={6} stroke="none" startAngle={90} endAngle={-270}>
                  {STATUS_LIST.map(s => <Cell key={s} fill={STATUS[s].color} />)}
                </Pie>
              </PieChart>
            </ResponsiveContainer>
            <div className="status-donut-center" aria-hidden="true">
              <b>{totalItems ? Math.round(((data.status_counts.ok ?? 0) / totalItems) * 100) : 0}%</b>
              <span>healthy</span>
            </div>
          </div>
          <ul className="status-legend">
            {STATUS_LIST.map(s => {
              const n = data.status_counts[s] ?? 0
              return (
                <li key={s}>
                  <a href="#/inventory">
                    <i style={{ background: STATUS[s].color }} />
                    <span className="label">{STATUS[s].label}</span>
                    <span className="bar"><span style={{ width: `${(n / Math.max(1, totalItems)) * 100}%`, background: STATUS[s].color }} /></span>
                    <b className="mono">{n}</b>
                  </a>
                </li>
              )
            })}
          </ul>
        </div>
      </Card>

      {sig && important.length > 3 && (
        <Card className="mb-4">
          <CardTitle className="mb-3">More market & location signals</CardTitle>
          <ul className="signal-list">
            {important.slice(3, 7).map(s => (
              <li key={s.id}><SeverityBadge severity={s.severity} /> <span className="tag">{KIND_LABEL[s.kind]}</span> <a href="#/signals">{s.title}</a></li>
            ))}
          </ul>
          <a href="#/signals">Review signals and suggested changes &rarr;</a>
        </Card>
      )}

      <div className="card table-wrap">
        <h2>Most urgent alerts</h2>
        <table className="mt-3">
          <thead>
            <tr>
              {th('status', 'Status')}{th('product', 'Product')}{th('location', 'Location')}{th('on_hand', 'On hand', true)}
              {th('days', 'Days left', true)}{th('demand', 'Daily demand', true)}
              {th('qty', 'Suggested order', true)}{th('supplier', 'Best supplier')}
            </tr>
          </thead>
          <tbody>
            {alerts.map(r => (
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
            {!data.alerts.length && <tr><td colSpan={8} className="empty">No urgent alerts.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  )
}
