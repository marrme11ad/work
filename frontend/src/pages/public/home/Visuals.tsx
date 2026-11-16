// Charts for the landing page, drawn with the same chart library and styling as the app itself.
// Every number is illustrative sample data, and the page says so.
import { Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, Pie, PieChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { LOCALE, t } from '../../../i18n'
import { SCORE_WEIGHTS } from './scoreWeights'

const AXIS = { fill: 'var(--muted)', fontSize: 12 }
const TIP = { borderRadius: 8, border: '1px solid var(--field-border)', background: 'var(--surface-3)', color: 'var(--text)', fontSize: 13 }
const TIP_TEXT = { color: 'var(--text)' }

/** A deterministic demand series that looks like real sales: a weekday pattern, slow growth and day-to-day noise. */
const WEEKDAY = [0.9, 0.94, 0.97, 1.0, 1.1, 1.18, 0.91]
/** A small seeded generator with good mixing, so the noise has no visible pattern. */
function random(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) >>> 0 // wraps round at 2^32, like the 32-bit arithmetic below (not rounding)
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
/** The level of demand: slow growth plus a gentle monthly swell. */
const level = (i: number, base = 40) => base + i * 0.12 + 3.5 * Math.sin(i / 9)
/** Past sales: the level, the weekday pattern, a persistent random drift and daily noise, with the odd promotion. */
function demand(n: number) {
  const rnd = random(20260901)
  let drift = 0
  return Array.from({ length: n }, (_, i) => {
    drift = drift * 0.8 + (rnd() - 0.5) * 5
    const spike = rnd() < 0.05 ? 1.25 + rnd() * 0.2 : 1
    return Math.max(8, level(i) * WEEKDAY[i % 7] * spike + drift + (rnd() - 0.5) * 9)
  })
}
/** What a forecast looks like: the weekday pattern on the smoothed level, without the noise. */
function expected(i: number) { return level(i) * WEEKDAY[i % 7] }

const START = new Date(2026, 8, 1)
const label = (i: number) => {
  const d = new Date(START); d.setDate(d.getDate() + i)
  return d.toLocaleDateString(LOCALE, { month: 'short', day: 'numeric' })
}

/** The last eight weeks of sales and a four-week forecast with its 80% range. */
export function ForecastChart({ height = 220 }: { height?: number }) {
  const past = 56, ahead = 28
  const series = demand(past + ahead)
  const data = series.map((v, i) => {
    const spread = 7 + Math.sqrt(Math.max(0, i - past + 1)) * 2.6
    return i < past
      ? { day: label(i), actual: Math.round(v), forecast: i === past - 1 ? Math.round(v) : undefined }
      : { day: label(i), forecast: Math.round(expected(i)), band: [Math.round(expected(i) - spread), Math.round(expected(i) + spread)] }
  })
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="day" tick={AXIS} stroke="var(--axis)" tickLine={false} interval={13} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} width={40} />
        <Tooltip contentStyle={TIP} itemStyle={TIP_TEXT} />
        <Area dataKey="band" stroke="none" fill="var(--accent)" fillOpacity={0.14} name={t('80% range')} isAnimationActive={false} />
        <Line dataKey="actual" stroke="var(--series-1)" strokeWidth={1.5} dot={false} name={t('Actual')} isAnimationActive={false} />
        <Line dataKey="forecast" stroke="var(--accent)" strokeWidth={2} strokeDasharray="5 4" dot={false} name={t('Forecast')} isAnimationActive={false} />
        <ReferenceLine x={label(past - 1)} stroke="var(--axis)" strokeDasharray="3 3" />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

/** Days of cover per item, as horizontal bars against the reorder point. */
export function CoverBars({ items, height = 190 }: { items: { name: string; days: number }[]; height?: number }) {
  const color = (d: number) => (d <= 0 ? 'var(--critical)' : d < 14 ? 'var(--serious)' : 'var(--good)')
  // names are translated here: the chart splits long names over two lines, which the page translator can't match
  const data = items.map(i => ({ ...i, name: t(i.name), shown: Math.max(0.6, i.days) }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 14, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" horizontal={false} />
        <XAxis type="number" tick={AXIS} stroke="var(--axis)" tickLine={false} unit=" d" domain={[0, 40]} />
        <YAxis type="category" dataKey="name" tick={{ ...AXIS, fill: 'var(--text-2)' }} axisLine={false} tickLine={false} width={124} />
        <Tooltip formatter={(_v: number, _n: string, p: { payload?: { days: number } }) => [`${p.payload?.days ?? 0} ${t('days')}`, t('Days of cover')]} contentStyle={TIP} itemStyle={TIP_TEXT} cursor={{ fill: 'var(--surface-2)' }} />
        <ReferenceLine x={14} stroke="var(--text)" strokeOpacity={0.5} strokeWidth={1.5} strokeDasharray="4 3" label={{ value: t('Reorder point'), fill: 'var(--muted)', fontSize: 12, position: 'top' }} />
        <Bar dataKey="shown" barSize={12} radius={[0, 3, 3, 0]} isAnimationActive={false}>
          {data.map(i => <Cell key={i.name} fill={color(i.days)} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/** The supplier score's five weighted parts, as a donut with the overall score in the middle. */
export function ScoreDonut({ score = 87, size = 150 }: { score?: number; size?: number }) {
  return (
    <div className="score-donut" style={{ width: size, height: size }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={SCORE_WEIGHTS} dataKey="weight" nameKey="label" innerRadius="70%" outerRadius="100%" paddingAngle={1.5} stroke="none"
               startAngle={90} endAngle={-270} isAnimationActive={false}>
            {SCORE_WEIGHTS.map(w => <Cell key={w.label} fill={w.color} />)}
          </Pie>
        </PieChart>
      </ResponsiveContainer>
      <div className="score-donut-center"><b>{score}</b><span>/ 100</span></div>
    </div>
  )
}

/** Forecast error of each model on a 28-day test. */
export function AccuracyBars({ height = 200 }: { height?: number }) {
  const data = [
    { model: t('Holt-Winters'), wape: 14.2, mae: 3.1, rmse: 4.0 },
    { model: t('Linear regression'), wape: 16.8, mae: 3.6, rmse: 4.5 },
    { model: t('Seasonal naive'), wape: 23.5, mae: 5.1, rmse: 6.6 },
  ]
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="model" tick={{ ...AXIS, fill: 'var(--text-2)' }} stroke="var(--axis)" tickLine={false} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} width={44} />
        <Tooltip contentStyle={TIP} itemStyle={TIP_TEXT} cursor={{ fill: 'var(--surface-2)' }} />
        <Legend iconType="square" iconSize={10} wrapperStyle={{ fontSize: 12, color: 'var(--text-2)' }} />
        <Bar dataKey="mae" name={t('MAE (units/day)')} fill="var(--accent)" barSize={18} radius={[3, 3, 0, 0]} isAnimationActive={false} />
        <Bar dataKey="rmse" name={t('RMSE (units/day)')} fill="#55544f" barSize={18} radius={[3, 3, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}
