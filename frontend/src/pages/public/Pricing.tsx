// Public pricing page: full billed amounts, renewal terms and tax, no hidden fees.
import { Check } from 'lucide-react'
import { useState } from 'react'
import { useApp } from '../../state/appContext'
import { planPrice } from '../../utils/format'

export default function Pricing() {
  const { site, go, user } = useApp()
  const [interval, setInterval] = useState<'monthly' | 'yearly'>('monthly')
  const b = site.billing
  return (
    <div className="marketing">
      <div className="mx-auto max-w-[680px] pt-6 pb-4 text-center max-md:pt-2">
        <p className="mb-2 text-[13px] font-semibold uppercase tracking-[0.08em] text-brand">Pricing</p>
        <h1 className="!text-[clamp(2rem,4.5vw,3.25rem)] !font-extrabold !leading-[1.08] !tracking-[-0.04em]">Simple pricing, no surprises</h1>
        <p className="lead mx-auto">One price per organization. The price shown is the full price, with no setup fees or hidden charges.</p>
      </div>
      {site.prices_are_examples && (
        <div className="notice warn" role="note"><b>Example prices.</b> These plans are placeholders and are not final.</div>
      )}
      <div className="tabs !mx-auto !mb-2 !flex w-fit" role="radiogroup" aria-label="Billing interval">
        <button role="radio" aria-checked={interval === 'monthly'} className={`px-4 py-1.5 rounded-lg font-medium ${interval === 'monthly' ? 'bg-card shadow-sm text-foreground' : 'text-muted-foreground'}`}
                onClick={() => setInterval('monthly')}>Monthly</button>
        <button role="radio" aria-checked={interval === 'yearly'} className={`px-4 py-1.5 rounded-lg font-medium ${interval === 'yearly' ? 'bg-card shadow-sm text-foreground' : 'text-muted-foreground'}`}
                onClick={() => setInterval('yearly')}>Yearly</button>
      </div>
      <div className="grid plans">
        {b.plans.map(p => {
          const price = interval === 'monthly' ? p.monthly : p.yearly
          const saving = p.monthly * 12 - p.yearly
          return (
            <div className="card plan transition-all duration-300 hover:-translate-y-1 hover:shadow-card" key={p.id}>
              <h2 className="!text-[18px]">{p.name}</h2>
              <p className="muted">{p.description}</p>
              <p className="price">{planPrice(site, price)}<span> / {interval === 'monthly' ? 'month' : 'year'}</span></p>
              <p className="muted small">
                {interval === 'monthly'
                  ? `Billed ${planPrice(site, price)} every month.`
                  : `Billed ${planPrice(site, price)} once a year (${planPrice(site, saving)} less than 12 monthly payments).`}
              </p>
              <ul>{p.limits.map(l => <li key={l}><Check aria-hidden="true" />{l}</li>)}</ul>
              <button className="btn primary w-full" onClick={() => go(user ? 'settings/billing' : 'signup')}>
                {user ? 'Choose in Billing settings' : 'Create an account'}
              </button>
            </div>
          )
        })}
      </div>
      <div className="card mx-auto max-w-[780px]" style={{ marginTop: 32 }}>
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
