// Public landing page. Describes only what the product actually does: no testimonials, no customer logos,
// no unverified numbers. Every picture of the product is drawn in code and labelled as sample data.
//
// Order: hero with a clickable product preview → the data sources it watches → how it works (a clickable
// pipeline diagram) → what it does (feature cards, each with its own small chart) → a reorder-point calculator
// that explains the maths → questions → call to action.
import {
  ArrowRight, Boxes, ChevronDown, ClipboardList, CloudLightning, Factory, FileSpreadsheet, Fuel, Globe2,
  MessageCircleQuestion, Newspaper, PartyPopper, Radar, ShieldCheck, Sparkles, TrendingUp, Euro, type LucideIcon,
} from 'lucide-react'
import { useState } from 'react'
import DemoButton from '../../components/DemoButton'
import { useApp } from '../../state/appContext'
import { SCORE_WEIGHTS } from './home/scoreWeights'
import { CoverBars, ForecastChart, ScoreDonut, SignalTimeline, Spark } from './home/Visuals'

/* ------------------------------------------------------------------ hero preview */

const PREVIEW_TABS = [
  { id: 'forecast', label: 'Forecast', icon: TrendingUp },
  { id: 'reorder', label: 'Reorder', icon: Boxes },
  { id: 'suppliers', label: 'Suppliers', icon: Factory },
] as const
type PreviewTab = (typeof PREVIEW_TABS)[number]['id']

const SAMPLE_ITEMS = [
  { name: 'Oat milk 1L', days: 0 },
  { name: 'Espresso beans 1kg', days: 6 },
  { name: 'Paper cups 12oz', days: 12 },
  { name: 'Cocoa powder 500g', days: 23 },
  { name: 'Cane sugar sticks', days: 34 },
]
const SAMPLE_SUPPLIERS = [
  { name: 'Northwind Roasters', score: 91 },
  { name: 'Alpine Dairy Co.', score: 84 },
  { name: 'Harbor Packaging', score: 72 },
  { name: 'Sunrise Imports', score: 58 },
]

function ProductPreview() {
  const [tab, setTab] = useState<PreviewTab>('forecast')
  return (
    <div className="preview-window">
      <div className="preview-bar">
        <span className="dots" aria-hidden="true"><i /><i /><i /></span>
        <div className="preview-tabs" role="tablist" aria-label="Product preview">
          {PREVIEW_TABS.map(({ id, label, icon: Icon }) => (
            <button key={id} role="tab" type="button" aria-selected={tab === id} aria-controls={`preview-${id}`} id={`preview-tab-${id}`}
                    className={tab === id ? 'active' : ''} onClick={() => setTab(id)}>
              <Icon aria-hidden="true" />{label}
            </button>
          ))}
        </div>
        <span className="sample-tag">Sample data</span>
      </div>

      <div className="preview-body" role="tabpanel" id={`preview-${tab}`} aria-labelledby={`preview-tab-${tab}`} key={tab}>
        {tab === 'forecast' && <>
          <div className="preview-kpis">
            <div><span>Next 30 days</span><b>2,418 units</b><Spark values={[30, 34, 31, 38, 36, 42, 40, 47]} color="var(--accent)" /></div>
            <div><span>Error vs baseline</span><b className="text-[var(--good-text)]">−31%</b><Spark values={[20, 18, 19, 15, 14, 12, 13, 11]} color="var(--lime)" /></div>
            <div><span>Weekly rhythm</span><b>Fri peak</b><Spark values={[8, 9, 10, 12, 18, 14, 7, 8]} color="var(--pink)" /></div>
          </div>
          <div className="preview-chart">
            <div className="preview-chart-head"><b>Espresso beans 1kg</b><span>daily units</span></div>
            <ForecastChart height={170} />
          </div>
        </>}
        {tab === 'reorder' && <>
          <div className="preview-chart-head"><b>Days of cover</b><span>dashed line = reorder point</span></div>
          <CoverBars items={SAMPLE_ITEMS} />
          <div className="preview-callout">
            <ClipboardList aria-hidden="true" />
            <span><b>3 purchase orders suggested</b> · grouped by supplier and warehouse</span>
          </div>
        </>}
        {tab === 'suppliers' && (
          <div className="flex items-center gap-5 max-sm:flex-col">
            <ScoreDonut score={91} size={150} />
            <ul className="supplier-rank">
              {SAMPLE_SUPPLIERS.map((s, i) => (
                <li key={s.name}>
                  <span className="rank mono">{i + 1}</span>
                  <span className="name">{s.name}</span>
                  <span className="bar"><span style={{ width: `${s.score}%` }} /></span>
                  <b className="mono">{s.score}</b>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ how it works */

const STEPS: { icon: LucideIcon; title: string; short: string; body: string; color: string }[] = [
  { icon: FileSpreadsheet, title: 'Bring your data', short: 'CSV or Excel', color: 'var(--accent)',
    body: 'Upload sales, stock, products and suppliers, with any file names and any column layout. The app works out what each file holds, you fix any wrong guesses, and a demo shows exactly what would change. Nothing changes until you accept.' },
  { icon: TrendingUp, title: 'Forecast demand', short: 'Per product', color: 'var(--pink)',
    body: 'A Holt-Winters model with weekly seasonality is tuned for each product on the last 28 days and compared with a simple baseline, so every forecast shows how much to trust it.' },
  { icon: Boxes, title: 'Find what runs out', short: 'Every location', color: 'var(--orange)',
    body: 'Safety stock, reorder point, days of cover and projected stockout date are worked out for every product at every location, using each supplier\'s measured lead time.' },
  { icon: ClipboardList, title: 'Order with confidence', short: 'Best supplier', color: 'var(--lime)',
    body: 'Suggestions are grouped into purchase orders by supplier and destination. Create drafts, place them, and receive them into stock, with role checks for buyers and warehouse staff.' },
]

function HowItWorks() {
  const [active, setActive] = useState(0)
  const step = STEPS[active]
  const Icon = step.icon
  return (
    <div className="pipeline">
      <ol className="pipeline-steps">
        {STEPS.map((s, i) => {
          const StepIcon = s.icon
          return (
            <li key={s.title}>
              <button type="button" className={i === active ? 'active' : ''} aria-pressed={i === active} onClick={() => setActive(i)}
                      style={{ ['--step' as string]: s.color }}>
                <span className="num mono">0{i + 1}</span>
                <span className="icon"><StepIcon aria-hidden="true" /></span>
                <span className="title">{s.title}</span>
                <span className="short">{s.short}</span>
              </button>
              {i < STEPS.length - 1 && <span className="pipeline-arrow" aria-hidden="true"><ArrowRight /></span>}
            </li>
          )
        })}
      </ol>
      <div className="pipeline-detail" key={active} style={{ ['--step' as string]: step.color }} aria-live="polite">
        <span className="icon"><Icon aria-hidden="true" /></span>
        <div>
          <h3>{step.title}</h3>
          <p>{step.body}</p>
        </div>
        <div className="pipeline-nav">
          <button type="button" className="btn small" disabled={active === 0} onClick={() => setActive(a => a - 1)}>Back</button>
          <button type="button" className="btn small primary" disabled={active === STEPS.length - 1} onClick={() => setActive(a => a + 1)}>Next step<ArrowRight aria-hidden="true" /></button>
        </div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ reorder-point calculator */

const Z95 = 1.65 // the same ~95% service level the app uses

function ReorderCalculator() {
  const [daily, setDaily] = useState(40)
  const [lead, setLead] = useState(10)
  const [swing, setSwing] = useState(25)
  const [onHand, setOnHand] = useState(900)
  const sigma = daily * (swing / 100)
  const leadDemand = daily * lead
  const safety = Math.round(Z95 * sigma * Math.sqrt(lead))
  const rop = Math.round(leadDemand + safety)
  const cover = Math.floor(onHand / daily)
  const orderIn = Math.max(0, Math.floor((onHand - rop) / daily))
  const max = Math.max(rop, onHand) * 1.15
  const status = onHand <= safety ? ['Critical', 'var(--critical)'] : onHand <= rop ? ['Reorder now', 'var(--orange)'] : ['Healthy', 'var(--lime)']

  const slider = (id: string, label: string, value: number, set: (n: number) => void, min: number, maxV: number, step: number, unit: string) => (
    <div className="calc-field">
      <label htmlFor={id}><span>{label}</span><b className="mono">{value.toLocaleString()} {unit}</b></label>
      <input id={id} type="range" min={min} max={maxV} step={step} value={value} onChange={e => set(Number(e.target.value))}
             style={{ ['--fill' as string]: `${((value - min) / (maxV - min)) * 100}%` }} />
    </div>
  )

  return (
    <div className="calc">
      <div className="calc-inputs">
        {slider('calc-daily', 'Average daily sales', daily, setDaily, 5, 150, 1, 'units')}
        {slider('calc-lead', 'Supplier lead time', lead, setLead, 1, 45, 1, 'days')}
        {slider('calc-swing', 'How much sales vary day to day', swing, setSwing, 0, 80, 5, '%')}
        {slider('calc-stock', 'Stock on hand', onHand, setOnHand, 0, 3000, 10, 'units')}
      </div>
      <div className="calc-result">
        <div className="calc-headline">
          <span className="badge" style={{ ['--tone' as string]: status[1] }}><span className="dot" />{status[0]}</span>
          <p>Reorder when stock falls to <b className="mono">{rop.toLocaleString()}</b> units.
            {onHand > rop ? <> At today&rsquo;s pace that&rsquo;s in about <b className="mono">{orderIn}</b> {orderIn === 1 ? 'day' : 'days'}.</> : <> You&rsquo;re there already.</>}</p>
        </div>
        <div className="stock-meter" aria-hidden="true">
          <span className="seg lead" style={{ width: `${(leadDemand / max) * 100}%` }}><i>Lead-time demand</i></span>
          <span className="seg safety" style={{ width: `${(safety / max) * 100}%` }}><i>Safety</i></span>
          <span className="marker" style={{ left: `${Math.min(100, (onHand / max) * 100)}%` }}><i>On hand</i></span>
        </div>
        <dl className="calc-math">
          <div><dt>Lead-time demand</dt><dd className="mono">{daily} × {lead} = {leadDemand.toLocaleString()}</dd></div>
          <div><dt>Safety stock</dt><dd className="mono">1.65 × {sigma.toFixed(1)} × √{lead} = {safety.toLocaleString()}</dd></div>
          <div><dt>Days of cover</dt><dd className="mono">{cover} days</dd></div>
        </dl>
        <p className="hint !m-0">The app does this for every product at every location, with demand from the forecast and lead times measured from your own purchase orders.</p>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ page */

const SOURCES: { icon: LucideIcon; label: string }[] = [
  { icon: Newspaper, label: 'News coverage (GDELT)' },
  { icon: CloudLightning, label: 'Severe weather (NWS, Open-Meteo)' },
  { icon: PartyPopper, label: 'Public holidays & factory closures' },
  { icon: Euro, label: 'Exchange rates (ECB)' },
  { icon: Fuel, label: 'Fuel prices (FRED)' },
  { icon: Globe2, label: 'Every location & supplier country' },
]

const FAQ = [
  ['Do I need clean, perfectly formatted spreadsheets?', 'No. Any .csv or .xlsx works, with any file names: title rows, semicolon or tab separators, currency symbols and common date formats are all handled. You check the matching before anything is imported, and the latest import can be undone for 14 days.'],
  ['How accurate are the forecasts?', 'Each product\'s forecast is tested on its last 28 days and compared with a simple seasonal baseline. The app shows you that error, so you can see where to trust the forecast and where to use your own judgement.'],
  ['Does the app place orders with my suppliers?', 'No. It suggests purchase orders and keeps track of them. A buyer or admin reviews, places and receives each order, and nothing is sent to suppliers automatically.'],
  ['What do signals change?', 'Nothing on their own. A signal such as a storm warning comes with a suggested change to demand or lead time. It only affects forecasts and reorder points once a buyer or admin applies it.'],
  ['Can I try it without my own data?', 'Yes. The demo opens a private sample company that is deleted after 24 hours, and every new account also starts with sample data.'],
]

// The site routes by the address's #fragment, so in-page jumps scroll instead of changing the address
const showHow = () => document.getElementById('how')?.scrollIntoView({ behavior: 'smooth', block: 'start' })

export default function Home() {
  const { site, user, go } = useApp()
  const primary = user
    ? <button className="btn vivid large" onClick={() => go('dashboard')}>Open the app<ArrowRight aria-hidden="true" /></button>
    : <button className="btn vivid large" onClick={() => go('signup')}>Start free with sample data<ArrowRight aria-hidden="true" /></button>

  return (
    <div className="marketing home">
      {/* Hero */}
      <section className="hero">
        <div className="hero-mesh" aria-hidden="true"><i /><i /><i /><i /></div>
        <div className="hero-grid">
          <div className="hero-copy">
            <button type="button" className="eyebrow-pill" onClick={showHow}>
              <Sparkles aria-hidden="true" />Supply chain planning for retail &amp; distribution<ArrowRight aria-hidden="true" />
            </button>
            <h1 className="display">
              Reorder the right stock, <em>before</em> <span className="grad-text">it runs out.</span>
            </h1>
            <p className="hero-lead">
              {site.product_name} reads your sales history, forecasts demand for every product and location,
              warns you about what&rsquo;s about to run out, and drafts the purchase orders, picking suppliers by their real delivery record.
            </p>
            <div className="hero-ctas">
              {primary}
              {!user && <DemoButton className="btn large" />}
              <button type="button" className="btn large ghost" onClick={showHow}>See how it works</button>
            </div>
            <ul className="hero-facts">
              <li><b className="mono">0</b> setup fees</li>
              <li><b className="mono">CSV · XLSX</b> any layout</li>
              <li><b className="mono">14 days</b> to undo an import</li>
            </ul>
          </div>
          <ProductPreview />
        </div>
      </section>

      {/* What it watches */}
      <section className="sources" aria-label="Public data the app checks every hour">
        <p>Checked every hour for your locations and supplier countries</p>
        <ul>{SOURCES.map(({ icon: Icon, label }) => <li key={label}><Icon aria-hidden="true" />{label}</li>)}</ul>
      </section>

      {/* How it works */}
      <section id="how" className="section" aria-labelledby="how-title">
        <div className="section-head">
          <p className="eyebrow">How it works</p>
          <h2 id="how-title" className="display-2">From a spreadsheet to a purchase order <em>in four steps</em></h2>
          <p className="section-lead">Click a step to see what happens at each stage.</p>
        </div>
        <HowItWorks />
      </section>

      {/* Features */}
      <section className="section" aria-labelledby="features-title">
        <div className="section-head">
          <p className="eyebrow">What it does</p>
          <h2 id="features-title" className="display-2">Everything a buyer needs, <em>in one place</em></h2>
        </div>
        <div className="bento">
          <article className="bento-card span-2 tone-violet">
            <header><span className="chip-icon"><TrendingUp aria-hidden="true" /></span><h3>Forecasts you can check</h3></header>
            <p>Holt-Winters with damped trend and weekly seasonality, tuned per product. Every forecast comes with an 80% range and its measured error against a simple baseline.</p>
            <div className="bento-visual"><ForecastChart height={150} /></div>
          </article>
          <article className="bento-card tone-orange">
            <header><span className="chip-icon"><Boxes aria-hidden="true" /></span><h3>Reorder alerts</h3></header>
            <p>Days of cover, reorder points and projected stockouts for every item at every location, plus a daily email digest.</p>
            <div className="bento-visual"><CoverBars items={SAMPLE_ITEMS.slice(0, 4)} /></div>
          </article>
          <article className="bento-card tone-pink">
            <header><span className="chip-icon"><Factory aria-hidden="true" /></span><h3>Supplier scorecards</h3></header>
            <p>Calculated from your purchase-order history, with risk flags.</p>
            <div className="bento-visual flex items-center gap-4">
              <ScoreDonut score={84} size={120} />
              <ul className="legend-list">
                {SCORE_WEIGHTS.map(w => <li key={w.label}><i style={{ background: w.color }} />{w.label}<b className="mono">{w.weight}%</b></li>)}
              </ul>
            </div>
          </article>
          <article className="bento-card span-2 tone-aqua">
            <header><span className="chip-icon"><Radar aria-hidden="true" /></span><h3>Market &amp; location signals</h3></header>
            <p>Spikes in news, severe weather, holidays, exchange rates and fuel prices come with a suggested change, like more demand before a storm or extra lead time before Lunar New Year. Nothing changes until a buyer applies it.</p>
            <div className="bento-visual"><SignalTimeline /></div>
          </article>
          <article className="bento-card tone-lime">
            <header><span className="chip-icon"><MessageCircleQuestion aria-hidden="true" /></span><h3>Ask in plain words</h3></header>
            <div className="mini-chat">
              <span className="q">What runs out next week?</span>
              <span className="a"><b>4 items</b> at 2 locations. Espresso beans first, on Tuesday.</span>
            </div>
            <p className="!mt-3">A rule-based assistant answers from your live data.</p>
          </article>
          <article className="bento-card tone-sun">
            <header><span className="chip-icon"><ShieldCheck aria-hidden="true" /></span><h3>Your data stays yours</h3></header>
            <p>Each organization has its own separate database. Export or delete everything at any time.</p>
            <ul className="tick-list"><li>Separate database per company</li><li>Export or delete any time</li><li>Roles for admins, buyers and warehouse staff</li></ul>
          </article>
        </div>
      </section>

      {/* Calculator */}
      <section className="section" aria-labelledby="calc-title">
        <div className="section-head">
          <p className="eyebrow">Try the maths</p>
          <h2 id="calc-title" className="display-2">When should you <em>reorder?</em></h2>
          <p className="section-lead">Move the sliders. This is the same reorder-point calculation the app runs for every product, at a 95% service level.</p>
        </div>
        <ReorderCalculator />
      </section>

      {/* Questions */}
      <section className="section narrow" aria-labelledby="faq-title">
        <div className="section-head">
          <p className="eyebrow">Questions</p>
          <h2 id="faq-title" className="display-2">Good to know</h2>
        </div>
        <div className="faq">
          {FAQ.map(([q, a]) => (
            <details key={q}>
              <summary>{q}<ChevronDown aria-hidden="true" /></summary>
              <p>{a}</p>
            </details>
          ))}
        </div>
      </section>

      {/* Call to action */}
      <section className="section">
        <div className="cta-band">
          <div className="cta-mesh" aria-hidden="true" />
          <h2 className="display-2">Stop guessing. <em>Start planning.</em></h2>
          <p>Start with sample data in a minute, then import your own when you&rsquo;re ready.</p>
          <div className="hero-ctas justify-center">
            <button className="btn large cta-white" onClick={() => go(user ? 'dashboard' : 'signup')}>{user ? 'Open the app' : 'Create an account'}<ArrowRight aria-hidden="true" /></button>
            <button className="btn large cta-outline" onClick={() => go('pricing')}>See pricing</button>
          </div>
        </div>
      </section>
    </div>
  )
}
