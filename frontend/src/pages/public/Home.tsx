// Public landing page. Describes only what the product actually does: no testimonials, no unverified numbers.
// The product preview is drawn with plain elements and labelled as sample data.
import { ArrowRight, Boxes, ClipboardList, Factory, FileSpreadsheet, MessageCircleQuestion, Radar, ShieldCheck, TrendingUp, type LucideIcon } from 'lucide-react'
import DemoButton from '../../components/DemoButton'
import { tone } from '../../lib/utils'
import { useApp } from '../../state/appContext'

const FEATURES: { icon: LucideIcon; title: string; body: string }[] = [
  { icon: TrendingUp, title: 'Demand forecasts', body: 'A Holt-Winters statistical model with weekly seasonality, tuned per product. Each forecast shows its measured error on recent data, compared with a simple baseline, so you can see how much to trust it.' },
  { icon: Boxes, title: 'Reorder alerts', body: 'Safety stock, reorder points and days of cover for every product at every location, plus a daily email digest of what needs action.' },
  { icon: Factory, title: 'Supplier scorecards', body: 'On-time rate, fill rate, defects, real versus quoted lead times, and cost, all calculated from your purchase-order history.' },
  { icon: ClipboardList, title: 'Suggested purchase orders', body: 'Recommendations are grouped by supplier and destination. Review them, create drafts, place them and receive them.' },
  { icon: Radar, title: 'Market & location signals', body: 'Hourly checks of news, severe weather, public holidays, exchange rates and fuel prices for your locations and supplier countries. Spikes come with a suggested change to forecasts or lead times that you can apply or dismiss.' },
  { icon: MessageCircleQuestion, title: 'Plain-language questions', body: 'Ask things like "what runs out next week?" A rule-based assistant answers from your live data.' },
  { icon: ShieldCheck, title: 'Your data stays yours', body: 'Import from CSV or Excel. Export or delete it at any time. Each organization\'s data is stored separately.' },
]

const STEPS = [
  { icon: FileSpreadsheet, title: 'Bring your data', body: 'Upload sales, stock, products and suppliers as CSV files or one Excel workbook. Every row is checked before anything changes.' },
  { icon: TrendingUp, title: 'See what is coming', body: 'Forecasts, reorder points and days of cover are worked out for every product at every location.' },
  { icon: ClipboardList, title: 'Order with confidence', body: 'Turn suggestions into purchase orders for the supplier with the best delivery record, then receive them into stock.' },
]

/** A small, static picture of the dashboard. Every number in it is made up and it says so. */
function ProductPreview() {
  const bars = [38, 44, 41, 52, 49, 58, 55, 63, 60, 68, 66, 74]
  return (
    <div aria-hidden="true" className="relative mx-auto w-full max-w-[560px] [perspective:1600px]">
      <div className="rounded-[20px] border border-white/15 bg-card/90 p-4 shadow-float backdrop-blur-xl transition-transform duration-700 lg:[transform:rotateY(-8deg)_rotateX(4deg)] lg:hover:[transform:none]">
        <div className="mb-3 flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]" /><span className="h-2.5 w-2.5 rounded-full bg-[#febc2e]" /><span className="h-2.5 w-2.5 rounded-full bg-[#28c840]" />
          <span className="ml-auto rounded-md bg-muted px-2 py-0.5 text-[10.5px] font-medium text-muted-foreground">Sample data</span>
        </div>
        <div className="grid grid-cols-3 gap-2.5">
          {[['Needs action', '12', 'var(--critical)'], ['Open POs', '8', 'var(--accent-3)'], ['On-time', '94%', 'var(--good)']].map(([l, v, t]) => (
            <div key={l} className="rounded-xl border border-border bg-background/60 p-3">
              <div className="text-[10.5px] text-muted-foreground">{l}</div>
              <div className="mt-1 text-xl font-bold tracking-tight" style={{ color: t }}>{v}</div>
            </div>
          ))}
        </div>
        <div className="mt-2.5 rounded-xl border border-border bg-background/60 p-3">
          <div className="mb-2 flex items-center justify-between text-[11px] text-muted-foreground"><span>Weekly revenue</span><span className="text-[var(--good-text)]">forecast &rarr;</span></div>
          <div className="flex h-24 items-end gap-1.5">
            {bars.map((h, i) => (
              <span key={i} className="flex-1 rounded-t-[4px]"
                    style={{ height: `${h + 20}%`, background: i >= 9 ? 'color-mix(in srgb, var(--series-2) 70%, transparent)' : 'linear-gradient(var(--accent-2), var(--accent))', opacity: i >= 9 ? 0.85 : 1 }} />
            ))}
          </div>
        </div>
        <div className="mt-2.5 space-y-1.5">
          {[['Oat milk 1L', 'Stockout', 'var(--critical)'], ['Espresso beans 1kg', 'Reorder', 'var(--serious)'], ['Paper cups 12oz', 'Healthy', 'var(--good)']].map(([n, s, t]) => (
            <div key={n} className="flex items-center justify-between rounded-lg bg-background/60 px-3 py-2 text-[12px]">
              <span className="font-medium">{n}</span>
              <span className="badge" style={tone(t)}><span className="dot" />{s}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export default function Home() {
  const { site, user, go } = useApp()
  return (
    <div className="marketing">
      {/* Hero: drifting teal gradient mesh behind the headline */}
      <section className="relative overflow-hidden border-b border-border">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          <div className="absolute -top-1/3 -left-1/4 h-[720px] w-[720px] rounded-full opacity-60 blur-3xl animate-[drift_18s_ease-in-out_infinite] dark:opacity-40"
               style={{ background: 'radial-gradient(circle, #2dd4bf 0%, transparent 65%)' }} />
          <div className="absolute -top-1/4 right-[-15%] h-[640px] w-[640px] rounded-full opacity-50 blur-3xl animate-[drift_22s_ease-in-out_infinite_reverse] dark:opacity-30"
               style={{ background: 'radial-gradient(circle, #22d3ee 0%, transparent 65%)' }} />
          <div className="absolute bottom-[-40%] left-1/3 h-[560px] w-[560px] rounded-full opacity-40 blur-3xl animate-[drift_26s_ease-in-out_infinite] dark:opacity-25"
               style={{ background: 'radial-gradient(circle, #34d399 0%, transparent 65%)' }} />
          <div className="absolute inset-0 opacity-[0.35] dark:opacity-[0.15]"
               style={{ backgroundImage: 'linear-gradient(var(--border) 1px, transparent 1px), linear-gradient(90deg, var(--border) 1px, transparent 1px)', backgroundSize: '48px 48px', maskImage: 'radial-gradient(ellipse at 30% 30%, black 20%, transparent 70%)', WebkitMaskImage: 'radial-gradient(ellipse at 30% 30%, black 20%, transparent 70%)' }} />
        </div>

        <div className="relative mx-auto grid max-w-[1200px] items-center gap-12 px-6 pt-16 pb-20 max-md:px-4 max-md:pt-10 max-md:pb-14 lg:grid-cols-[1.1fr_1fr]">
          <div>
            <a href="#/pricing" className="mb-6 inline-flex items-center gap-2 rounded-full border border-border bg-card/70 px-3 py-1 text-[12.5px] font-medium text-subtle no-underline shadow-sm backdrop-blur hover:text-foreground">
              <span className="h-1.5 w-1.5 rounded-full bg-brand" />Supply chain planning for retail and distribution<ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
            </a>
            <h1 className="!text-[clamp(2.4rem,5.5vw,4.25rem)] !leading-[1.04] !tracking-[-0.045em] font-extrabold">
              Know what to reorder,{' '}
              <span className="bg-gradient-to-r from-[#0d9488] via-[#14b8a6] to-[#06b6d4] bg-clip-text text-transparent dark:from-[#2dd4bf] dark:via-[#5eead4] dark:to-[#22d3ee]">from whom, and when</span>
            </h1>
            <p className="lead !text-[18px] !mt-6 max-md:!text-[16px]">
              {site.product_name} forecasts demand from your sales history, flags items that are about to run out and suggests
              purchase orders, using your suppliers' real delivery records.
            </p>
            <div className="toolbar !mb-4 !mt-8">
              {user
                ? <button className="btn primary large" onClick={() => go('dashboard')}>Open the app<ArrowRight aria-hidden="true" /></button>
                : <><button className="btn primary large" onClick={() => go('signup')}>Create an account<ArrowRight aria-hidden="true" /></button><DemoButton /></>}
              <button className="btn large ghost" onClick={() => go('pricing')}>See pricing</button>
            </div>
            <p className="muted small max-w-[560px]">
              {site.demo_enabled && 'Try the demo without signing up: you get a private sample company that is deleted after 24 hours. '}
              New accounts also start with sample data, so you can explore before importing your own.
            </p>
          </div>
          <ProductPreview />
        </div>
      </section>

      {/* Features */}
      <section className="mx-auto max-w-[1200px] px-6 py-20 max-md:px-4 max-md:py-14" aria-labelledby="features-title">
        <div className="mb-10 max-w-[640px]">
          <p className="mb-2 text-[13px] font-semibold uppercase tracking-[0.08em] text-brand">What it does</p>
          <h2 id="features-title" className="!m-0 !text-[clamp(1.75rem,3.5vw,2.5rem)] !font-bold !leading-tight !tracking-[-0.035em]">Everything a buyer needs, from one place</h2>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, body }, i) => (
            <div key={title} className={`card group transition-all duration-300 hover:-translate-y-1 hover:shadow-card ${i === 0 ? 'md:col-span-2' : ''} ${i === FEATURES.length - 1 ? 'lg:col-span-2' : ''}`}>
              <div className="kpi-icon transition-transform duration-300 group-hover:scale-110"><Icon aria-hidden="true" /></div>
              <h3 className="!mt-0 !mb-2 !text-[16px] !font-semibold !tracking-tight">{title}</h3>
              <p className="!m-0 !text-[14px] leading-relaxed text-subtle">{body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section className="border-y border-border bg-card/50" aria-labelledby="how-title">
        <div className="mx-auto max-w-[1200px] px-6 py-20 max-md:px-4 max-md:py-14">
          <p className="mb-2 text-[13px] font-semibold uppercase tracking-[0.08em] text-brand">How it works</p>
          <h2 id="how-title" className="!mb-10 !text-[clamp(1.75rem,3.5vw,2.5rem)] !font-bold !leading-tight !tracking-[-0.035em]">From spreadsheet to purchase order</h2>
          <ol className="!m-0 grid list-none gap-6 !p-0 md:grid-cols-3">
            {STEPS.map(({ icon: Icon, title, body }, i) => (
              <li key={title} className="relative !m-0">
                <div className="mb-4 flex items-center gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-[#2dd4bf] to-[#0e7490] text-white shadow-md"><Icon aria-hidden="true" className="h-5 w-5" /></span>
                  <span className="text-[13px] font-semibold text-muted-foreground">Step {i + 1}</span>
                </div>
                <h3 className="!mt-0 !mb-1.5 !text-[17px] !tracking-tight">{title}</h3>
                <p className="!m-0 text-subtle leading-relaxed">{body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Closing call to action */}
      <section className="mx-auto max-w-[1200px] px-6 py-20 max-md:px-4 max-md:py-14">
        <div className="relative overflow-hidden rounded-3xl px-8 py-14 text-center text-white shadow-float max-md:px-5 max-md:py-10"
             style={{ background: 'linear-gradient(120deg, #0f766e 0%, #0d9488 35%, #0891b2 75%, #4f46e5 120%)' }}>
          <div aria-hidden="true" className="pointer-events-none absolute -top-24 -right-24 h-72 w-72 rounded-full bg-white/15 blur-3xl" />
          <h2 className="!m-0 !text-[clamp(1.6rem,3.2vw,2.4rem)] !font-bold !tracking-[-0.03em] text-white">Stop guessing what to order</h2>
          <p className="mx-auto !mt-3 !mb-8 max-w-[560px] text-[16px] text-white/85">Start with sample data, then import your own when you're ready.</p>
          <div className="flex flex-wrap justify-center gap-3">
            <button className="btn large !border-transparent !bg-white !text-[#0b3b37] hover:!bg-white/90" onClick={() => go(user ? 'dashboard' : 'signup')}>{user ? 'Open the app' : 'Create an account'}<ArrowRight aria-hidden="true" /></button>
            <button className="btn large !border-white/40 !bg-white/10 !text-white hover:!bg-white/20" onClick={() => go('pricing')}>See pricing</button>
          </div>
        </div>
      </section>
    </div>
  )
}
