// The landing page's hero picture: two stock crates drawn as a dot matrix (the lid in the accent colour) on a
// faint dot grid, with the kind of notes the app attaches to stock. Pure SVG, decorative, computed once.

type Pt = [number, number]
type Box = { cx: number; y: number; w: number; h: number }

const W = 560, H = 440, STEP = 6.5

function inside([x, y]: Pt, poly: Pt[]) {
  let hit = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j]
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit
  }
  return hit
}

function faces({ cx, y, w, h }: Box): Pt[][] {
  const top: Pt[] = [[cx, y], [cx + w, y + w / 2], [cx, y + w], [cx - w, y + w / 2]]
  const left: Pt[] = [[cx - w, y + w / 2], [cx, y + w], [cx, y + w + h], [cx - w, y + w / 2 + h]]
  const right: Pt[] = [[cx, y + w], [cx + w, y + w / 2], [cx + w, y + w / 2 + h], [cx, y + w + h]]
  return [top, left, right]
}

// Back crate first, so the front one covers it
const BOXES: Box[] = [
  { cx: 200, y: 112, w: 92, h: 92 },
  { cx: 344, y: 150, w: 128, h: 118 },
  { cx: 338, y: 58, w: 64, h: 60 },
]

// 0 = lid, 1 = left side, 2 = right side; the plank seams leave gaps in the sides
const DOTS: { x: number; y: number; face: number }[] = (() => {
  const out: { x: number; y: number; face: number }[] = []
  for (let gy = STEP; gy < H; gy += STEP) {
    for (let gx = STEP; gx < W; gx += STEP) {
      let face = -1
      for (const b of BOXES) {
        const f = faces(b)
        for (let k = 0; k < 3; k++) if (inside([gx, gy], f[k])) face = k
      }
      if (face >= 0) out.push({ x: gx, y: gy, face })
    }
  }
  return out
})()

const FACE_STYLE = [
  { fill: 'var(--accent-2)', opacity: 0.95 },
  { fill: 'var(--text)', opacity: 0.62 },
  { fill: 'var(--text)', opacity: 0.32 },
]

// Note → where its leader line ends on the picture (viewBox units)
const HERO_NOTES: { text: string; x: number; y: number; at: Pt; tone?: 'warn' }[] = [
  { text: 'Reorder 240 u', x: 6, y: 16, at: [200, 160] },
  { text: 'Stockout in 6 d', x: 70, y: 6, at: [338, 92], tone: 'warn' },
  { text: 'PO-1042 drafted', x: 76, y: 74, at: [430, 300] },
  { text: 'Storm · demand +15%', x: 2, y: 80, at: [250, 330] },
]

export default function HeroArt() {
  return (
    <div className="hero-art" aria-hidden="true">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet">
        <defs>
          <pattern id="hero-grid" width={STEP * 2} height={STEP * 2} patternUnits="userSpaceOnUse">
            <circle cx={STEP} cy={STEP} r="1" style={{ fill: 'var(--hero-dot)' }} />
          </pattern>
          <radialGradient id="hero-fade">
            <stop offset="0.55" stopColor="white" />
            <stop offset="1" stopColor="black" />
          </radialGradient>
          <mask id="hero-mask"><rect width={W} height={H} fill="url(#hero-fade)" /></mask>
        </defs>
        <rect width={W} height={H} fill="url(#hero-grid)" mask="url(#hero-mask)" />
        {[0, 1, 2].map(f => (
          <g key={f} style={{ fill: FACE_STYLE[f].fill }} opacity={FACE_STYLE[f].opacity}>
            {DOTS.filter(d => d.face === f).map(d => <rect key={`${d.x},${d.y}`} x={d.x - 2} y={d.y - 2} width="4" height="4" rx="0.8" />)}
          </g>
        ))}
        {HERO_NOTES.map(n => (
          <g key={n.text}>
            <line x1={(n.x / 100) * W + 40} y1={(n.y / 100) * H + 12} x2={n.at[0]} y2={n.at[1]} style={{ stroke: 'var(--accent-2)' }} strokeWidth="1" opacity="0.7" />
            <circle cx={n.at[0]} cy={n.at[1]} r="3" style={{ fill: 'var(--accent-2)' }} />
          </g>
        ))}
      </svg>
      {HERO_NOTES.map(n => (
        <span key={n.text} className={`hero-note${n.tone ? ` ${n.tone}` : ''}`} style={{ left: `${n.x}%`, top: `${n.y}%`, translate: n.x > 50 ? '-45% 0' : undefined }}>{n.text}</span>
      ))}
    </div>
  )
}
