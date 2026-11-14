// Small hand-drawn SVG charts for the landing page. All numbers are made up for illustration and the page says so.
// They use the theme's CSS variables directly (fill="var(--...)" works inside inline SVG).
import { SCORE_WEIGHTS } from './scoreWeights'

/** A deterministic demand series: weekly rhythm, gentle growth, a little noise. */
function demand(n: number, base = 40) {
  return Array.from({ length: n }, (_, i) => base + i * 0.35 + 9 * Math.sin((i / 7) * Math.PI * 2) + 4 * Math.sin(i * 1.7))
}

function path(values: number[], x: (i: number) => number, y: (v: number) => number) {
  return values.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
}

/** History, a dashed forecast and its shaded 80% range. */
export function ForecastChart({ height = 180, showLabels = true }: { height?: number; showLabels?: boolean }) {
  const W = 520, H = height, pad = 8
  const hist = demand(42)
  const fut = demand(56).slice(41)
  const all = [...hist, ...fut]
  const max = Math.max(...all) + 14, min = Math.min(...all) - 14
  const x = (i: number) => pad + (i / (all.length - 1)) * (W - pad * 2)
  const y = (v: number) => H - pad - ((v - min) / (max - min)) * (H - pad * 2 - 14)
  const fx = (i: number) => x(i + 41)
  const upper = fut.map((v, i) => v + 3 + i * 0.9)
  const lower = fut.map((v, i) => v - 3 - i * 0.9)
  const band = `${path(upper, fx, y)} ${lower.map((_, i) => `L${fx(lower.length - 1 - i).toFixed(1)},${y(lower[lower.length - 1 - i]).toFixed(1)}`).join(' ')} Z`
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" aria-hidden="true">
      <defs>
        <linearGradient id="fc-hist" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="var(--accent)" stopOpacity="0.28" />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="fc-band" x1="0" x2="1">
          <stop offset="0" stopColor="var(--pink)" stopOpacity="0.28" />
          <stop offset="1" stopColor="var(--orange)" stopOpacity="0.18" />
        </linearGradient>
      </defs>
      {[0.25, 0.5, 0.75].map(f => <line key={f} x1={pad} x2={W - pad} y1={H * f} y2={H * f} stroke="var(--grid)" strokeDasharray="2 4" />)}
      <path d={`${path(hist, x, y)} L${x(hist.length - 1)},${H} L${x(0)},${H} Z`} fill="url(#fc-hist)" />
      <path d={band} fill="url(#fc-band)" />
      <path d={path(hist, x, y)} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinejoin="round" className="draw-line" />
      <path d={path(fut, fx, y)} fill="none" stroke="var(--pink)" strokeWidth="2.5" strokeDasharray="6 5" strokeLinecap="round" />
      <line x1={x(41)} x2={x(41)} y1={10} y2={H - pad} stroke="var(--text)" strokeOpacity="0.25" strokeDasharray="3 3" />
      <circle cx={x(41)} cy={y(hist[41])} r="5" fill="var(--surface)" stroke="var(--accent)" strokeWidth="2.5" />
      {showLabels && <>
        <text x={x(41) - 6} y={14} textAnchor="end" className="svg-label">history</text>
        <text x={x(41) + 6} y={14} className="svg-label" fill="var(--pink)">forecast · 80% range</text>
      </>}
    </svg>
  )
}

/** Days of cover per item against the reorder line. */
export function CoverBars({ items }: { items: { name: string; days: number }[] }) {
  const max = 40
  return (
    <ul className="cover-bars">
      {items.map(({ name, days }) => {
        const tone = days <= 0 ? 'var(--critical)' : days < 10 ? 'var(--orange)' : days < 20 ? 'var(--sun)' : 'var(--lime)'
        return (
          <li key={name}>
            <span className="name">{name}</span>
            <span className="track">
              <span className="fill" style={{ width: `${Math.max(3, (Math.min(days, max) / max) * 100)}%`, background: tone }} />
              <span className="reorder-line" style={{ left: `${(14 / max) * 100}%` }} />
            </span>
            <span className="days mono">{days <= 0 ? 'out' : `${days}d`}</span>
          </li>
        )
      })}
    </ul>
  )
}


/** The supplier score as a donut of its five weighted parts. */
export function ScoreDonut({ score = 87, size = 168 }: { score?: number; size?: number }) {
  const r = 58, c = 2 * Math.PI * r
  let offset = 0
  return (
    <svg viewBox="0 0 160 160" width={size} height={size} aria-hidden="true" className="flex-none">
      <circle cx="80" cy="80" r={r} fill="none" stroke="var(--surface-2)" strokeWidth="18" />
      {SCORE_WEIGHTS.map(w => {
        const len = (w.weight / 100) * c
        const el = <circle key={w.label} cx="80" cy="80" r={r} fill="none" stroke={w.color} strokeWidth="18"
                           strokeDasharray={`${len - 3} ${c - len + 3}`} strokeDashoffset={-offset} transform="rotate(-90 80 80)" />
        offset += len
        return el
      })}
      <text x="80" y="80" textAnchor="middle" className="svg-big">{score}</text>
      <text x="80" y="100" textAnchor="middle" className="svg-label">score / 100</text>
    </svg>
  )
}

/** Signals on a two-week timeline. */
export function SignalTimeline() {
  const events = [
    { day: 2, label: 'Storm warning', tone: 'var(--critical)', row: 0 },
    { day: 5, label: 'Public holiday', tone: 'var(--accent)', row: 1 },
    { day: 8, label: 'Fuel price up 6%', tone: 'var(--orange)', row: 0 },
    { day: 11, label: 'Factory closures', tone: 'var(--pink)', row: 1 },
  ]
  return (
    <svg viewBox="0 0 320 120" className="block h-auto w-full" aria-hidden="true">
      <line x1="10" x2="310" y1="62" y2="62" stroke="var(--axis)" strokeWidth="2" strokeLinecap="round" />
      {Array.from({ length: 15 }, (_, d) => <line key={d} x1={10 + d * 21.4} x2={10 + d * 21.4} y1="58" y2="66" stroke="var(--axis)" />)}
      {events.map(e => {
        const cx = 10 + e.day * 21.4, up = e.row === 0
        return (
          <g key={e.label}>
            <line x1={cx} x2={cx} y1={62} y2={up ? 34 : 90} stroke={e.tone} strokeWidth="1.5" strokeDasharray="2 2" />
            <circle cx={cx} cy="62" r="6" fill={e.tone} className="pulse-dot" />
            <rect x={cx - 46} y={up ? 12 : 90} width="92" height="22" rx="11" fill={e.tone} fillOpacity="0.12" />
            <text x={cx} y={up ? 27 : 105} textAnchor="middle" className="svg-chip" fill={e.tone}>{e.label}</text>
          </g>
        )
      })}
      <text x="10" y="118" className="svg-label">today</text>
      <text x="310" y="118" textAnchor="end" className="svg-label">+14 days</text>
    </svg>
  )
}

/** A sparkline for KPI tiles. */
export function Spark({ values, color }: { values: number[]; color: string }) {
  const W = 100, H = 28
  const max = Math.max(...values), min = Math.min(...values)
  const x = (i: number) => (i / (values.length - 1)) * W
  const y = (v: number) => H - 2 - ((v - min) / (max - min || 1)) * (H - 4)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-7 w-full" preserveAspectRatio="none" aria-hidden="true">
      <path d={path(values, x, y)} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  )
}
