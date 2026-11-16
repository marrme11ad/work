// Forecasts: product list, and per-product demand chart with sourcing options.
import { useMemo, useState } from 'react'
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ModelErrors, ModelName, Product, SupplierOption } from '../../api/types'
import { StatusBadge } from '../../components/Badges'
import { tone } from '../../lib/utils'
import { ChartFrame } from '../../components/ChartFrame'
import EditDialog from '../../components/EditDialog'
import { LinkRow } from '../../components/LinkRow'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useSort, type SortColumns } from '../../hooks/useSort'
import { useThemeColors } from '../../hooks/useThemeColors'
import { api } from '../../api/client'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { pct, shortDate } from '../../utils/format'
import { DASH, DOWN, MINUS, UP } from '../../utils/symbols'

interface ForecastData {
  product: { id: number; sku: string; name: string; category: string; price: number; case_pack: number; primary_supplier_id: number }
  points: { date: string; actual?: number; forecast?: number; lower?: number; upper?: number; adjusted?: number }[]
  params: Record<string, number>
  wape: number; naive_wape: number; next_30: number; last_30: number
  model: ModelName; metrics: Partial<Record<'holt_winters' | 'linear_regression' | 'seasonal_naive', ModelErrors>>
  adjustments: string[]; adjusted_next_30: number | null
  suppliers: SupplierOption[]
}

type FcPoint = ForecastData['points'][number]

function FcTooltip({ active, payload, label }: { active?: boolean; payload?: { payload: FcPoint }[]; label?: string }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="tooltip">
      <div className="t-head">{shortDate(label ?? '')}</div>
      {p.actual != null && <div className="t-row">Actual: <b>{p.actual} units</b></div>}
      {p.forecast != null && <>
        <div className="t-row">Forecast: <b>{p.forecast.toFixed(1)} units</b></div>
        <div className="t-row muted">80% range {p.lower?.toFixed(1)} &ndash; {p.upper?.toFixed(1)}</div>
      </>}
      {p.adjusted != null && p.adjusted !== p.forecast && <div className="t-row">With signal adjustments: <b>{p.adjusted.toFixed(1)} units</b></div>}
    </div>
  )
}

const MODEL_LABEL: Record<string, string> = {
  holt_winters: 'Holt-Winters', linear_regression: 'Linear regression', seasonal_naive: 'Seasonal naive (baseline)', average: 'Average (short history)',
}

/** How each model did on the last 28 days it didn't see. The model in use is marked; lower is better in every column. */
function ModelComparison({ data }: { data: ForecastData }) {
  const names = (['holt_winters', 'linear_regression', 'seasonal_naive'] as const).filter(n => data.metrics[n])
  if (!names.length) return <p className="muted">Not enough sales history to test models yet (needs about seven weeks).</p>
  const best = (k: keyof ModelErrors) => Math.min(...names.map(n => data.metrics[n]![k]))
  return (
    <div className="table-wrap">
      <table className="model-table">
        <thead><tr><th>Model</th><th className="num">WAPE</th><th className="num">MAE (units/day)</th><th className="num">RMSE (units/day)</th></tr></thead>
        <tbody>
          {names.map(n => {
            const m = data.metrics[n]!
            return (
              <tr key={n} className={n === data.model ? 'chosen' : ''}>
                <td>{MODEL_LABEL[n]}{n === data.model && <span className="tag ml-2">In use</span>}</td>
                {(['wape', 'mae', 'rmse'] as const).map(k => (
                  <td key={k} className={`num${m[k] === best(k) ? ' best' : ''}`}>{k === 'wape' ? pct(m[k]) : m[k].toFixed(2)}</td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

const PRODUCT_COLUMNS: SortColumns<Product> = {
  product: p => p.name, category: p => p.category, last: p => p.last_30d, next: p => p.forecast_30d,
  change: p => (p.last_30d ? p.forecast_30d / p.last_30d - 1 : 0), wape: p => p.wape, mae: p => p.mae, rmse: p => p.rmse,
  model: p => p.model, on_hand: p => p.on_hand,
  stock: p => ({ stockout: 0, critical: 1, reorder: 2, on_order: 3, overstock: 4, ok: 5 } as const)[p.worst_status],
}

function ProductList() {
  const { data, error } = useApi<Product[]>('/products')
  const [category, setCategory] = useState('all')
  const [q, setQ] = useState('')
  const rows = useMemo(() => (data ?? []).filter(p =>
    (category === 'all' || p.category === category) && (!q || `${p.name} ${p.sku}`.toLowerCase().includes(q.toLowerCase()))),
  [data, category, q])
  const { sorted, th } = useSort(rows, PRODUCT_COLUMNS)
  if (!data) return <Loading error={error} />
  const cats = [...new Set(data.map(p => p.category))]
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Demand forecasts</h1>
          <p className="sub">Two models are tested for every product on the last 28 days: Holt-Winters (weekly seasonality and trend) and linear regression (trend plus a weekday effect). The more accurate one is used. WAPE, MAE and RMSE are its errors on that test; lower is better.</p>
        </div>
      </div>
      <div className="toolbar">
        <input type="search" aria-label="Search product or SKU" placeholder="Search product or SKU" value={q} onChange={e => setQ(e.target.value)} />
        <select value={category} onChange={e => setCategory(e.target.value)} aria-label="Category">
          <option value="all">All categories</option>
          {cats.map(c => <option key={c}>{c}</option>)}
        </select>
      </div>
      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              {th('product', 'Product')}{th('category', 'Category')}{th('last', 'Last 30d', true)}{th('next', 'Next 30d', true)}
              {th('change', 'Change', true)}{th('model', 'Model')}{th('wape', 'WAPE', true)}{th('mae', 'MAE', true)}{th('rmse', 'RMSE', true)}{th('on_hand', 'On hand', true)}{th('stock', 'Stock')}
            </tr>
          </thead>
          <tbody>
            {sorted.map(p => {
              const ch = p.last_30d ? p.forecast_30d / p.last_30d - 1 : 0
              return (
                <LinkRow key={p.id} href={`#/forecast/${p.id}`}>
                  <td><a href={`#/forecast/${p.id}`}>{p.name}</a> <span className="muted">{p.sku}</span></td>
                  <td>{p.category}</td>
                  <td className="num">{p.last_30d.toLocaleString()}</td>
                  <td className="num"><b>{p.forecast_30d.toLocaleString()}</b></td>
                  <td className="num"><span aria-hidden="true">{ch >= 0 ? UP : DOWN}</span> {ch >= 0 ? '+' : MINUS}{Math.abs(Math.round(ch * 100))}%</td>
                  <td className="whitespace-nowrap">{MODEL_LABEL[p.model] ?? p.model}</td>
                  <td className="num">{pct(p.wape)}</td>
                  <td className="num">{p.mae.toFixed(2)}</td>
                  <td className="num">{p.rmse.toFixed(2)}</td>
                  <td className="num">{p.on_hand.toLocaleString()}</td>
                  <td><StatusBadge status={p.worst_status} /></td>
                </LinkRow>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}

export default function Forecast({ productId }: { productId: number | null }) {
  const [location, setLocation] = useState('all')
  const { user } = useApp()
  const editable = can(user, 'editData')
  const { data: allSuppliers } = useApi<{ id: number; name: string }[]>(editable && productId ? '/suppliers' : null)
  const { data, error, reload } = useApi<ForecastData>(productId ? `/forecast/${productId}${location !== 'all' ? `?location_id=${location}` : ''}` : null)
  const { data: meta } = useApi<{ as_of: string; locations: { id: number; name: string }[] }>('/meta')
  const c = useThemeColors()

  if (!productId) return <ProductList />
  if (!data || data.product.id !== productId) return <Loading error={error} />

  const change = data.last_30 ? data.next_30 / data.last_30 - 1 : 0
  const better = data.naive_wape ? 1 - data.wape / data.naive_wape : 0

  return (
    <>
      <div className="page-head">
        <div>
          <a className="btn small" href="#/forecast">&larr; All products</a>
          <h1 style={{ marginTop: 10 }}>{data.product.name}</h1>
          <p className="sub">{data.product.sku} &middot; {data.product.category} &middot; ${data.product.price.toFixed(2)} &middot; case of {data.product.case_pack}</p>
          {editable && (
            <div className="toolbar !mt-3 !mb-0">
              <EditDialog title="Edit product" buttonLabel="Edit product"
                note="The SKU can't be changed here, because imports recognise products by it."
                initial={{ name: data.product.name, category: data.product.category, price: String(data.product.price),
                  case_pack: String(data.product.case_pack), primary_supplier_id: String(data.product.primary_supplier_id) }}
                fields={[
                  { key: 'name', label: 'Name' },
                  { key: 'category', label: 'Category' },
                  { key: 'price', label: 'Selling price ($)', type: 'number', min: 0, step: '0.01' },
                  { key: 'case_pack', label: 'Units per case', type: 'number', min: 1, step: '1', hint: 'Suggested orders are rounded up to whole cases.' },
                  { key: 'primary_supplier_id', label: 'Main supplier', type: 'select',
                    options: (allSuppliers ?? []).map(s => ({ value: String(s.id), label: s.name })) },
                ]}
                onSave={async v => {
                  await api.patch(`/products/${data.product.id}`, {
                    ...(v.name !== undefined && { name: v.name }), ...(v.category !== undefined && { category: v.category }),
                    ...(v.price !== undefined && { price: Number(v.price) }), ...(v.case_pack !== undefined && { case_pack: Number(v.case_pack) }),
                    ...(v.primary_supplier_id !== undefined && { primary_supplier_id: Number(v.primary_supplier_id) }),
                  })
                  reload()
                }} />
              <EditDialog title="Set a supplier's cost" buttonLabel="Set a supplier's cost"
                note="What this supplier charges per unit. A supplier that doesn't sell this product yet is added as an option."
                initial={{ supplier_id: String(data.product.primary_supplier_id), unit_cost: String(data.suppliers.find(o => o.supplier_id === data.product.primary_supplier_id)?.unit_cost ?? '') }}
                fields={[
                  { key: 'supplier_id', label: 'Supplier', type: 'select', options: (allSuppliers ?? []).map(s => ({ value: String(s.id), label: s.name })) },
                  { key: 'unit_cost', label: 'Unit cost ($)', type: 'number', min: 0, step: '0.01' },
                ]}
                onSave={async v => {
                  const supplier = v.supplier_id ?? String(data.product.primary_supplier_id)
                  const cost = Number(v.unit_cost ?? data.suppliers.find(o => String(o.supplier_id) === supplier)?.unit_cost)
                  if (!(cost > 0)) throw new Error('Enter a unit cost above 0')
                  await api.put(`/products/${data.product.id}/costs/${supplier}`, { unit_cost: cost })
                  reload()
                }} />
            </div>
          )}
        </div>
        <label className="sr-only" htmlFor="fc-location">Location</label>
        <select id="fc-location" value={location} onChange={e => setLocation(e.target.value)}>
          <option value="all">All locations</option>
          {meta?.locations.map(l => <option key={l.id} value={l.id}>{l.name}</option>)}
        </select>
      </div>

      <div className="grid kpis">
        <div className="card kpi"><div className="label">Forecast, next 30 days</div><div className="value">{data.next_30.toLocaleString()} units</div>
          <div className="hint">{`${change >= 0 ? '+' : ''}${Math.round(change * 100)}% vs last 30 days (${data.last_30.toLocaleString()})`}</div>
          {data.adjusted_next_30 != null && <div className="hint">{data.adjusted_next_30.toLocaleString()} units with signal adjustments</div>}</div>
        <div className="card kpi"><div className="label">Backtest error (WAPE)</div><div className="value">{pct(data.wape)}</div>
          <div className="hint">{better > 0 ? `${Math.round(better * 100)}% better than the naive baseline (${pct(data.naive_wape)})` : `No better than the naive baseline (${pct(data.naive_wape)})`}</div></div>
        <div className="card kpi"><div className="label">Model in use</div><div className="value" style={{ fontSize: 18, marginTop: 8 }}>{MODEL_LABEL[data.model] ?? data.model}</div>
          <div className="hint">{data.model === 'holt_winters'
            ? <>&alpha; {data.params.alpha} &middot; &beta; {data.params.beta} &middot; &gamma; {data.params.gamma} (level, trend, seasonality)</>
            : data.model === 'linear_regression'
              ? <>Trend {data.params.slope_per_day >= 0 ? '+' : ''}{data.params.slope_per_day} units/day, plus a weekday effect</>
              : 'Too little history to test a model'}</div></div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <h2>Model accuracy on the last 28 days</h2>
        <p className="hint !mt-0">Each model is fitted without the last 28 days, then compared with what really sold. WAPE is the total miss as a share of sales,
          MAE the average miss per day in units, RMSE the same but weighting big misses more. The model with the lowest WAPE is used.</p>
        <ModelComparison data={data} />
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <h2>Daily demand: last 120 days and 60-day forecast</h2>
        <div className="chart-legend">
          <span><i className="swatch" style={{ background: c.series1 }} />Actual units</span>
          <span><i className="swatch dashed" style={{ borderColor: c.series2 }} />Forecast</span>
          <span><i className="swatch" style={{ background: c.series2, opacity: 0.25, height: 10 }} />80% range</span>
          {data.adjustments.length > 0 && <span><i className="swatch" style={{ background: c.series2 }} />With signal adjustments</span>}
        </div>
        {data.adjustments.length > 0 && (
          <div className="notice">
            <a href="#/signals">Signal adjustments</a> applied to this forecast: {data.adjustments.join('; ')}.
          </div>
        )}
        <ChartFrame
          summary={`Line chart of daily demand for ${data.product.name}: the last 120 days of actual units sold, then a 60-day forecast averaging ${(data.next_30 / 30).toFixed(1)} units a day over the next 30 days, with an 80% range band.`}
          table={<table><thead><tr><th>Date</th><th className="num">Actual</th><th className="num">Forecast</th><th className="num">80% range</th>
            {data.adjustments.length > 0 && <th className="num">With adjustments</th>}</tr></thead>
            <tbody>{data.points.map(p => <tr key={p.date}><td>{shortDate(p.date)}</td><td className="num">{p.actual ?? DASH}</td>
              <td className="num">{p.forecast?.toFixed(1) ?? DASH}</td><td className="num">{p.lower != null ? `${p.lower.toFixed(1)}${DASH}${p.upper!.toFixed(1)}` : DASH}</td>
              {data.adjustments.length > 0 && <td className="num">{p.adjusted?.toFixed(1) ?? DASH}</td>}</tr>)}</tbody></table>}>
        <ResponsiveContainer width="100%" height={300}>
          <ComposedChart data={data.points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis dataKey="date" tickFormatter={shortDate} tick={{ fill: c.muted, fontSize: 12 }} stroke={c.axis} minTickGap={50} />
            <YAxis tick={{ fill: c.muted, fontSize: 12 }} axisLine={false} tickLine={false} width={40} />
            <Tooltip content={<FcTooltip />} cursor={{ stroke: c.axis }} />
            <Area dataKey={(d: FcPoint) => (d.upper != null ? [d.lower, d.upper] : null)} stroke="none"
                  fill={c.series2} fillOpacity={0.15} isAnimationActive={false} activeDot={false} />
            <Line dataKey="actual" stroke={c.series1} strokeWidth={1.5} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} />
            <Line dataKey="forecast" stroke={c.series2} strokeWidth={2} strokeDasharray="5 4" dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} />
            {data.adjustments.length > 0 && <Line dataKey="adjusted" stroke={c.series2} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} />}
            {meta && <ReferenceLine x={meta.as_of} stroke={c.axis} label={{ value: 'Today', fill: c.muted, fontSize: 12, position: 'insideTopLeft' }} />}
          </ComposedChart>
        </ResponsiveContainer>
        </ChartFrame>
      </div>

      <div className="card">
        <h2>Sourcing options</h2>
        <p className="sub" style={{ marginTop: -6, marginBottom: 10 }}>
          Value score = supplier score, minus a penalty for cost premium and lead time.
        </p>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Supplier</th><th className="num">Unit cost</th><th className="num">Premium</th><th className="num">Lead time</th>
              <th className="num">On-time</th><th className="num">Supplier score</th><th className="num">Value score</th><th /></tr></thead>
            <tbody>
              {data.suppliers.map(s => (
                <LinkRow key={s.supplier_id} href={`#/suppliers/${s.supplier_id}`}>
                  <td><a href={`#/suppliers/${s.supplier_id}`}>{s.supplier}</a></td>
                  <td className="num">${s.unit_cost.toFixed(2)}</td>
                  <td className="num">{s.cost_premium ? `+${Math.round(s.cost_premium * 100)}%` : 'cheapest'}</td>
                  <td className="num">{s.lead_days} d</td>
                  <td className="num">{pct(s.on_time_rate)}</td>
                  <td className="num">{s.supplier_score}</td>
                  <td className="num"><b>{s.value_score}</b></td>
                  <td>{s.recommended && <span className="badge" style={tone('var(--good)')}><span className="dot" aria-hidden="true">&#x2713;</span>Recommended</span>}</td>
                </LinkRow>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}
