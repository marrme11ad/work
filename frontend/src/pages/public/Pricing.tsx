// Public pricing page: full billed amounts, renewal terms and tax, no hidden fees.
import { useState } from 'react'
import { useApp } from '../../state/appContext'
import { planPrice } from '../../utils/format'

export default function Pricing() {
  const { site, go, user } = useApp()
  const [interval, setInterval] = useState<'monthly' | 'yearly'>('monthly')
  const b = site.billing
  return (
    <div className="marketing">
      <h1>Pricing</h1>
      <p className="lead">One price per organization. The price shown is the full price, with no setup fees or hidden charges.</p>
      {site.prices_are_examples && (
        <div className="notice warn" role="note"><b>Example prices.</b> These plans are placeholders and are not final.</div>
      )}
      <div className="chips" role="radiogroup" aria-label="Billing interval">
        <button role="radio" aria-checked={interval === 'monthly'} className={`chip ${interval === 'monthly' ? 'active' : ''}`}
                onClick={() => setInterval('monthly')}>Monthly</button>
        <button role="radio" aria-checked={interval === 'yearly'} className={`chip ${interval === 'yearly' ? 'active' : ''}`}
                onClick={() => setInterval('yearly')}>Yearly</button>
      </div>
      <div className="grid plans">
        {b.plans.map(p => {
          const price = interval === 'monthly' ? p.monthly : p.yearly
          const saving = p.monthly * 12 - p.yearly
          return (
            <div className="card plan" key={p.id}>
              <h2>{p.name}</h2>
              <p className="muted">{p.description}</p>
              <p className="price">{planPrice(site, price)}<span> / {interval === 'monthly' ? 'month' : 'year'}</span></p>
              <p className="muted small">
                {interval === 'monthly'
                  ? `Billed ${planPrice(site, price)} every month.`
                  : `Billed ${planPrice(site, price)} once a year (${planPrice(site, saving)} less than 12 monthly payments).`}
              </p>
              <ul>{p.limits.map(l => <li key={l}>{l}</li>)}</ul>
              <button className="btn primary" onClick={() => go(user ? 'settings/billing' : 'signup')}>
                {user ? 'Choose in Billing settings' : 'Create an account'}
              </button>
            </div>
          )
        })}
      </div>
      <div className="card" style={{ marginTop: 16 }}>
        <h2>The fine print, in plain words</h2>
        <ul>
          <li>{b.tax_note}</li>
          <li>Subscriptions renew automatically at the end of each period until you cancel. Cancel any time in Settings &rarr; Billing. You keep access until the end of the period you've paid for.</li>
          <li>{b.money_back_days}-day money-back guarantee on your first payment. See the <a href="#/legal/refunds">Refund Policy</a>.</li>
          <li>We'll email you at least 30 days before any price increase.</li>
        </ul>
      </div>
    </div>
  )
}
