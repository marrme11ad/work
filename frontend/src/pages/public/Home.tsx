// Public landing page.
import DemoButton from '../../components/DemoButton'
import { useApp } from '../../state/appContext'

/** Public landing page. Describes only what the product actually does: no testimonials, no unverified numbers. */
export default function Home() {
  const { site, go } = useApp()
  return (
    <div className="marketing">
      <section className="hero">
        <h1>Know what to reorder, from whom, and when</h1>
        <p className="lead">
          {site.product_name} forecasts demand from your sales history, flags items that are about to run out and suggests
          purchase orders, using your suppliers' real delivery records.
        </p>
        <div className="toolbar">
          <button className="btn primary large" onClick={() => go('signup')}>Create an account</button>
          <DemoButton />
          <button className="btn large" onClick={() => go('pricing')}>See pricing</button>
        </div>
        <p className="muted">
          {site.demo_enabled && 'Try the demo without signing up: you get a private sample company that is deleted after 24 hours. '}
          New accounts also start with sample data, so you can explore before importing your own.
        </p>
      </section>

      <section className="features" aria-label="What it does">
        <div className="card">
          <h2>Demand forecasts</h2>
          <p>A Holt-Winters statistical model with weekly seasonality, tuned per product. Each forecast shows its measured error
            on recent data, compared with a simple baseline, so you can see how much to trust it.</p>
        </div>
        <div className="card">
          <h2>Reorder alerts</h2>
          <p>Safety stock, reorder points and days of cover for every product at every location, plus a daily email digest of what needs action.</p>
        </div>
        <div className="card">
          <h2>Supplier scorecards</h2>
          <p>On-time rate, fill rate, defects, real versus quoted lead times, and cost, all calculated from your purchase-order history.</p>
        </div>
        <div className="card">
          <h2>Suggested purchase orders</h2>
          <p>Recommendations are grouped by supplier and destination. Review them, create drafts, place them and receive them.</p>
        </div>
        <div className="card">
          <h2>Market & location signals</h2>
          <p>Hourly checks of news, severe weather, public holidays, exchange rates and fuel prices for your locations and supplier
            countries. Spikes come with a suggested change to forecasts or lead times that you can apply or dismiss.</p>
        </div>
        <div className="card">
          <h2>Plain-language questions</h2>
          <p>Ask things like "what runs out next week?" A rule-based assistant answers from your live data.</p>
        </div>
        <div className="card">
          <h2>Your data stays yours</h2>
          <p>Import from CSV or Excel. Export or delete it at any time. Each organization's data is stored separately.</p>
        </div>
      </section>
    </div>
  )
}
