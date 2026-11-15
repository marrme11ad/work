// Public landing page. Describes only what the product actually does: no testimonials, no customer logos,
// no unverified numbers. Every chart of the product is labelled as sample data.
//
// Order: hero with a product preview → the public data it watches → how it works → what it does → forecast
// accuracy → a reorder-point calculator that explains the maths → questions → call to action.
import {
  ArrowRight, Boxes, ChevronDown, ClipboardList, CloudLightning, Euro, Factory, FileSpreadsheet, Fuel, Globe2,
  MessageCircleQuestion, Newspaper, PartyPopper, Radar, ShieldCheck, TrendingUp, type LucideIcon,
} from 'lucide-react'
import { useState } from 'react'
import DemoButton from '../../components/DemoButton'
import { useApp } from '../../state/appContext'
import { SCORE_WEIGHTS } from './home/scoreWeights'
import { AccuracyBars, CoverBars, ForecastChart, ScoreDonut } from './home/Visuals'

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
  { name: 'Northwind Roasters', score: 91, onTime: '96%', lead: '6.2 / 6 d' },
  { name: 'Alpine Dairy Co.', score: 84, onTime: '90%', lead: '3.4 / 3 d' },
  { name: 'Harbor Packaging', score: 72, onTime: '78%', lead: '15.1 / 12 d' },
  { name: 'Sunrise Imports', score: 58, onTime: '61%', lead: '34.0 / 28 d' },
]

function ProductPreview() {
  const [tab, setTab] = useState<PreviewTab>('forecast')
  const panel = (id: PreviewTab) => ({
    className: 'preview-body', role: 'tabpanel', id: `preview-${id}`, 'aria-labelledby': `preview-tab-${id}`,
    'aria-hidden': tab !== id, inert: tab !== id, 'data-active': tab === id,
  })
  return (
    <div className="preview-window">
      <div className="preview-bar">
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

      {/* All three panels share one grid cell and only the active one is shown, so the window is always as tall as the
          tallest panel and does not jump when the tab changes. */}
      <div className="preview-stack">
        <div {...panel('forecast')}>
          <div className="preview-kpis">
            <div><span>Next 30 days</span><b>1,486 units</b></div>
            <div><span>WAPE</span><b>14.2%</b></div>
            <div><span>MAE / RMSE</span><b>3.1 / 4.0</b></div>
          </div>
          <div className="preview-chart-head"><b>Espresso beans 1kg</b><span>Units per day &middot; Holt-Winters</span></div>
          <ForecastChart height={210} />
        </div>
        <div {...panel('reorder')}>
          <div className="preview-chart-head"><b>Days of cover</b><span>Main warehouse</span></div>
          <CoverBars items={SAMPLE_ITEMS} height={230} />
          <div className="preview-callout"><ClipboardList aria-hidden="true" /><span><b>3 purchase orders suggested</b>, grouped by supplier and warehouse</span></div>
        </div>
        <div {...panel('suppliers')}>
          <div className="table-wrap"><table className="preview-table">
            <thead><tr><th>Supplier</th><th className="num">Score</th><th className="num">On time</th><th className="num">Lead (real / promised)</th></tr></thead>
            <tbody>{SAMPLE_SUPPLIERS.map(s => (
              <tr key={s.name}><td>{s.name}</td><td className="num"><span className="score-bar" aria-hidden="true"><span style={{ width: `${s.score}%` }} /></span>{s.score}</td>
                <td className="num">{s.onTime}</td><td className="num">{s.lead}</td></tr>
            ))}</tbody>
          </table></div>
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
  const status = onHand <= safety ? ['Critical', 'var(--critical)'] : onHand <= rop ? ['Reorder now', 'var(--orange)'] : ['Healthy', 'var(--good)']

  const slider = (id: string, label: string, value: number, set: (n: number) => void, min: number, maxV: number, step: number, unit: string) => (
    <div className="calc-field">
      <label htmlFor={id}><span>{label}</span><b>{value.toLocaleString()} {unit}</b></label>
      <input id={id} type="range" min={min} max={maxV} step={step} value={value} onChange={e => set(Number(e.target.value))}
             style={{ ['--fill' as string]: `${((value - min) / (maxV - min)) * 100}%` }} />
    </div>
  )

  return (
    <div className="calc">
      <div className="calc-inputs">
        {slider('calc-daily', 'Average daily sales', daily, setDaily, 5, 150, 1, 'units')}
        {slider('calc-lead', 'Supplier lead time', lead, setLead, 1, 45, 1, 'days')}
        {slider('calc-swing', 'Day-to-day variation in sales', swing, setSwing, 0, 80, 5, '%')}
        {slider('calc-stock', 'Stock on hand', onHand, setOnHand, 0, 3000, 10, 'units')}
      </div>
      <div className="calc-result">
        <div className="calc-headline">
          <span className="badge" style={{ ['--tone' as string]: status[1] }}><span className="dot" />{status[0]}</span>
          <p>Reorder point: <b>{rop.toLocaleString()} units</b>.{' '}
            {onHand > rop ? <>At the current rate of sales, stock reaches it in about <b>{orderIn} {orderIn === 1 ? 'day' : 'days'}</b>.</> : <>Stock is already at or below it.</>}</p>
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

const STEPS: { icon: LucideIcon; title: string; body: string }[] = [
  { icon: FileSpreadsheet, title: 'Bring your data', body: 'Upload sales, stock, products and suppliers as CSV or Excel, in any layout. You confirm what was recognised and see exactly what will change before anything is applied.' },
  { icon: TrendingUp, title: 'Forecast demand', body: 'Holt-Winters and linear regression are tested on each product’s last 28 days; the more accurate model is used, and its WAPE, MAE and RMSE are shown.' },
  { icon: Boxes, title: 'Find what runs out', body: 'Safety stock, reorder point, days of cover and projected stockout date for every product at every location, using measured supplier lead times.' },
  { icon: ClipboardList, title: 'Order with confidence', body: 'Suggestions are grouped into purchase orders by supplier and destination. Create drafts, place them and receive them into stock, with role-based permissions.' },
]

const FAQ = [
  ['Do I need clean, perfectly formatted spreadsheets?', 'No. Any .csv or .xlsx works, with any file names: title rows, semicolon or tab separators, currency symbols and common date formats are all handled. You check the matching before anything is imported, and the latest import can be undone for 14 days.'],
  ['How accurate are the forecasts?', 'For every product, Holt-Winters and linear regression are fitted without the last 28 days and then compared with what really sold, next to a seasonal-naive baseline. The app shows each model’s WAPE, MAE and RMSE and uses the more accurate one, so you can see where to trust the forecast.'],
  ['Does the app place orders with my suppliers?', 'No. It suggests purchase orders and keeps track of them. A manager or admin reviews, places and receives each order, and nothing is sent to suppliers automatically.'],
  ['What do signals change?', 'Nothing on their own. A signal such as a storm warning comes with a suggested change to demand or lead time. It only affects forecasts and reorder points once a manager or admin applies it.'],
  ['Can I try it without my own data?', 'Yes. The demo opens a private sample company that is deleted after 24 hours, and you can upload your own files into it. Every new account also starts with sample data.'],
]

// The site routes by the address's #fragment, so in-page jumps scroll instead of changing the address
const showHow = () => document.getElementById('how')?.scrollIntoView({ behavior: 'smooth', block: 'start' })

export default function Home() {
  const { site, user, go } = useApp()

  return (
    <div className="marketing home">
      {/* Hero */}
      <section className="hero">
        <div className="hero-grid">
          <div className="hero-copy">
            <p className="eyebrow">Supply chain planning for retail &amp; distribution</p>
            <h1 className="display">Reorder the right stock before it runs out.</h1>
            <p className="hero-lead">
              {site.product_name} forecasts demand for every product and location from your sales history, flags what is about to
              run out, and drafts purchase orders using your suppliers&rsquo; measured delivery performance.
            </p>
            <div className="hero-ctas">
              {user
                ? <button className="btn primary large" onClick={() => go('dashboard')}>Open the app<ArrowRight aria-hidden="true" /></button>
                : <><button className="btn primary large" onClick={() => go('signup')}>Start with sample data<ArrowRight aria-hidden="true" /></button><DemoButton className="btn large" /></>}
              <button type="button" className="btn large ghost" onClick={showHow}>How it works</button>
            </div>
            <dl className="hero-facts">
              <div><dt>Forecast models</dt><dd>Holt-Winters &middot; Linear regression</dd></div>
              <div><dt>Accuracy metrics</dt><dd>WAPE &middot; MAE &middot; RMSE</dd></div>
              <div><dt>Data import</dt><dd>CSV &middot; XLSX, any layout</dd></div>
            </dl>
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
          <h2 id="how-title" className="display-2">From a spreadsheet to a purchase order</h2>
        </div>
        <ol className="steps-row">
          {STEPS.map(({ icon: Icon, title, body }, i) => (
            <li key={title}>
              <span className="step-num">0{i + 1}</span>
              <Icon aria-hidden="true" className="step-icon" />
              <h3>{title}</h3>
              <p>{body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Features */}
      <section className="section" aria-labelledby="features-title">
        <div className="section-head">
          <p className="eyebrow">What it does</p>
          <h2 id="features-title" className="display-2">Everything a buyer needs, in one place</h2>
        </div>
        <div className="feature-grid">
          <article className="feature wide">
            <header><TrendingUp aria-hidden="true" /><h3>Demand forecasts</h3></header>
            <p>Two statistical models per product, tested on recent data. Every forecast comes with an 80% range and its measured error.</p>
            <ForecastChart height={200} />
          </article>
          <article className="feature">
            <header><Boxes aria-hidden="true" /><h3>Reorder alerts</h3></header>
            <p>Days of cover and reorder points for every item at every location, plus a daily email digest.</p>
            <CoverBars items={SAMPLE_ITEMS.slice(0, 4)} height={170} />
          </article>
          <article className="feature">
            <header><Factory aria-hidden="true" /><h3>Supplier scorecards</h3></header>
            <p>Calculated from your purchase-order history, with risk flags.</p>
            <div className="flex items-center gap-5">
              <ScoreDonut score={84} size={120} />
              <ul className="legend-list">
                {SCORE_WEIGHTS.map(w => <li key={w.label}><i style={{ background: w.color }} />{w.label}<b>{w.weight}%</b></li>)}
              </ul>
            </div>
          </article>
          <article className="feature">
            <header><Radar aria-hidden="true" /><h3>Market &amp; location signals</h3></header>
            <p>News spikes, severe weather, holidays, exchange rates and fuel prices come with a suggested change to demand or lead time. Nothing changes until a manager applies it.</p>
            <table className="mini-table">
              <tbody>
                <tr><th scope="row"><span className="sev high" />Storm warning</th><td>Demand +15%</td></tr>
                <tr><th scope="row"><span className="sev medium" />Lunar New Year</th><td>Lead time +10 d</td></tr>
                <tr><th scope="row"><span className="sev low" />Public holiday</th><td>No change</td></tr>
              </tbody>
            </table>
          </article>
          <article className="feature">
            <header><MessageCircleQuestion aria-hidden="true" /><h3>Assistant</h3></header>
            <p>Ask questions in your own words, such as &ldquo;what runs out next week?&rdquo;, and get answers from your live data.</p>
            <ul className="tick-list"><li>Answers with tables</li><li>AI answers when your admin turns them on</li></ul>
          </article>
          <article className="feature">
            <header><ShieldCheck aria-hidden="true" /><h3>Your data stays yours</h3></header>
            <p>Each organization has its own separate database. Export or delete everything at any time.</p>
            <ul className="tick-list"><li>Separate database per company</li><li>Roles for admins, managers and employees</li></ul>
          </article>
        </div>
      </section>

      {/* Accuracy */}
      <section className="section" aria-labelledby="acc-title">
        <div className="split">
          <div>
            <p className="eyebrow">Forecast accuracy</p>
            <h2 id="acc-title" className="display-2">Measured, not assumed</h2>
            <p className="section-lead">Every product&rsquo;s models are tested on the 28 most recent days they haven&rsquo;t seen. You see three standard error measures and which model won.</p>
            <dl className="metric-defs">
              <div><dt>WAPE</dt><dd>Total absolute error as a share of total sales. Comparable across fast and slow sellers; used to choose the model.</dd></div>
              <div><dt>MAE</dt><dd>Mean absolute error: the average miss per day, in units.</dd></div>
              <div><dt>RMSE</dt><dd>Root mean squared error: like MAE, but large misses count more.</dd></div>
            </dl>
          </div>
          <div className="card">
            <div className="preview-chart-head"><b>Error by model, one product</b><span>Sample data &middot; lower is better</span></div>
            <AccuracyBars height={240} />
          </div>
        </div>
      </section>

      {/* Calculator */}
      <section className="section" aria-labelledby="calc-title">
        <div className="section-head">
          <p className="eyebrow">Reorder point</p>
          <h2 id="calc-title" className="display-2">When should you reorder?</h2>
          <p className="section-lead">Adjust the inputs. This is the same reorder-point calculation the app runs for every product, at a 95% service level.</p>
        </div>
        <ReorderCalculator />
      </section>

      {/* Questions */}
      <section className="section narrow" aria-labelledby="faq-title">
        <div className="section-head">
          <p className="eyebrow">Questions</p>
          <h2 id="faq-title" className="display-2">Frequently asked questions</h2>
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
          <h2 className="display-2">Plan purchasing with data, not guesswork.</h2>
          <p>Start with sample data, then import your own when you&rsquo;re ready.</p>
          <div className="hero-ctas justify-center">
            <button className="btn large cta-white" onClick={() => go(user ? 'dashboard' : 'signup')}>{user ? 'Open the app' : 'Create an account'}<ArrowRight aria-hidden="true" /></button>
            <button className="btn large cta-outline" onClick={() => go('pricing')}>See pricing</button>
          </div>
        </div>
      </section>
    </div>
  )
}
