// Settings > Billing: plan, Stripe checkout and portal, cancel, resume and money-back refund.
import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { FormError } from '../../components/FormFields'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { planPrice } from '../../utils/format'
import { isStripePage } from '../../utils/safeLinks'
import { DASH, DOT } from '../../utils/symbols'

interface Billing {
  plan: string | null; interval: 'monthly' | 'yearly' | null; status: string; active: boolean
  current_period_end: string | null; cancel_at_period_end: boolean; money_back_until: string | null
  money_back_available: boolean; payment_status: string | null; has_billing_account: boolean
  payments_connected: boolean; test_mode: boolean
}

export default function BillingTab() {
  const { site } = useApp()
  // Coming back from Stripe Checkout / the Customer Portal: pull the latest state straight from Stripe.
  const [returnedFrom] = useState(() => new URLSearchParams(window.location.search))
  const checkout = returnedFrom.get('checkout')
  const fromStripe = checkout === 'success' || returnedFrom.get('portal') === 'return'
  const [syncTick, setSyncTick] = useState(0)
  const { data, error, reload } = useApi<Billing>(fromStripe ? `/billing?sync=true&t=${syncTick}` : '/billing')
  const [interval, setInterval] = useState<'monthly' | 'yearly'>('monthly')
  const [err, setErr] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(checkout === 'cancelled' ? "Checkout cancelled. You haven't been charged." : null)
  const [busy, setBusy] = useState(false)
  // 'pending' until Stripe confirms the new subscription after Checkout, then 'done' (cleared by any later action)
  const [arrival, setArrival] = useState<'pending' | 'done' | null>(checkout === 'success' ? 'pending' : null)

  useEffect(() => {
    if (window.location.search) history.replaceState(null, '', window.location.pathname + window.location.hash)
  }, [])
  // Stripe confirms payment within seconds; re-check a few times before giving up.
  useEffect(() => {
    if (arrival !== 'pending' || !data) return
    if (data.active) { setArrival('done'); return }
    if (syncTick >= 5) return
    const t = setTimeout(() => setSyncTick(n => n + 1), 2000)
    return () => clearTimeout(t)
  }, [arrival, data, syncTick])

  const act = async (fn: () => Promise<unknown>, done?: string) => {
    setErr(null); setBusy(true); setArrival(null)
    try { await fn(); if (done) setMsg(done); reload() } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const goToStripe = (path: string, body: object) => act(async () => {
    const r = await api.post<{ url: string }>(path, body)
    if (!isStripePage(r.url)) throw new Error('The payment page address was not recognised. Nothing was charged.')
    window.location.assign(r.url)
  })

  if (!data) return <Loading error={error} />
  const plan = site.billing.plans.find(p => p.id === data.plan)
  const date = (s: string | null) => s ? new Date(s).toLocaleDateString('en-US', { dateStyle: 'medium' }) : DASH
  const price = (p: { monthly: number; yearly: number }, i: string | null) => planPrice(site, i === 'yearly' ? p.yearly : p.monthly)
  const per = (i: string | null) => i === 'yearly' ? 'year' : 'month'

  const choose = (p: typeof site.billing.plans[number]) => {
    const terms = `${p.name}: ${price(p, interval)} per ${per(interval)} plus any tax. It renews automatically until you cancel.`
    if (!data.payments_connected) {
      if (confirm(`Record the ${terms} (Payments aren't connected, so nothing is charged.)`))
        void act(() => api.post('/billing/subscribe', { plan: p.id, interval }))
    } else if (!data.active) {
      if (confirm(`Subscribe to ${terms}\n\nYou'll go to Stripe's secure checkout page, which shows the exact total including tax before you pay.`))
        void goToStripe('/billing/checkout', { plan: p.id, interval })
    } else {
      // Stripe's confirmation page shows the prorated amount (upgrades) or the change date (downgrades) before anything happens
      void goToStripe('/billing/portal', { plan: p.id, interval })
    }
  }

  return (
    <div className="grid" style={{ maxWidth: 860 }}>
      {!data.payments_connected && (
        <div className="notice warn" role="note">
          <b>Payments aren't connected yet.</b> Choosing a plan here records it but doesn't charge anything. Add your Stripe keys
          to take payments (see README).
        </div>
      )}
      {data.test_mode && <div className="notice" role="note"><b>Stripe test mode.</b> Use Stripe's test cards. No real money moves.</div>}
      <div role="status" aria-live="polite">
        {arrival === 'done' && <div className="notice">Payment received. Your {plan?.name} plan is active.</div>}
        {arrival === 'pending' && (syncTick < 5
          ? <div className="notice">Confirming your payment with Stripe&hellip;</div>
          : <div className="notice">Stripe hasn't confirmed your payment yet. Refresh this page in a minute. If you were charged, your plan will appear here.</div>)}
        {msg && <div className="notice">{msg}</div>}
      </div>
      {data.payment_status === 'failed' && data.active && (
        <div className="notice error" role="alert">
          <b>Your last payment failed.</b> Update your payment method to keep your subscription.{' '}
          <button className="btn small" disabled={busy} onClick={() => goToStripe('/billing/portal', {})}>Update payment method</button>
        </div>
      )}
      <FormError error={err} />

      <div className="card">
        <h2>Current plan</h2>
        {data.active && plan ? (
          <>
            <p><b>{plan.name}</b>, {price(plan, data.interval)} per {per(data.interval)} plus any tax.
              {data.status === 'past_due' && <> <b>Payment overdue.</b></>}</p>
            <p>{data.cancel_at_period_end
              ? <>Cancelled. You have access until <b>{date(data.current_period_end)}</b>, and you won't be charged again.</>
              : <>Renews automatically on <b>{date(data.current_period_end)}</b>.</>}</p>
            <div className="toolbar">
              {data.cancel_at_period_end
                ? <button className="btn" disabled={busy} onClick={() => act(() => api.post('/billing/resume'), 'Subscription resumed.')}>Resume subscription</button>
                : <button className="btn" disabled={busy} onClick={() => confirm(`Cancel your subscription? You'll keep access until ${date(data.current_period_end)} and won't be charged again.`)
                    && act(() => api.post('/billing/cancel'), `Cancelled. You have access until ${date(data.current_period_end)}.`)}>Cancel subscription</button>}
              {data.payments_connected && data.has_billing_account &&
                <button className="btn" disabled={busy} onClick={() => goToStripe('/billing/portal', {})}>Payment method & invoices</button>}
            </div>
            {data.money_back_available && (
              <div className="notice" style={{ marginTop: 12 }}>
                You're within the {site.billing.money_back_days}-day money-back guarantee (until {date(data.money_back_until)}).{' '}
                {data.payments_connected
                  ? <button className="btn small" disabled={busy} onClick={() => confirm(
                      'Cancel now and get a full refund of your first payment? Your subscription ends immediately.')
                      && act(() => api.post('/billing/refund'), 'Refund issued and subscription ended. Refunds usually reach your account within 5-10 business days.')}>
                      Cancel and get a full refund</button>
                  : <>Email {site.business.support_email} for a full refund.</>}
                {' '}See the <a href="#/legal/refunds">Refund Policy</a>.
              </div>
            )}
          </>
        ) : <p>No active subscription.</p>}
      </div>

      <div className="card">
        <h2>{data.active ? 'Change plan' : 'Choose a plan'}</h2>
        <div className="chips" role="radiogroup" aria-label="Billing interval" style={{ marginBottom: 12 }}>
          {(['monthly', 'yearly'] as const).map(i => (
            <button key={i} role="radio" aria-checked={interval === i} className={`chip ${interval === i ? 'active' : ''}`} onClick={() => setInterval(i)}>
              {i === 'monthly' ? 'Monthly' : 'Yearly'}
            </button>
          ))}
        </div>
        <table>
          <thead><tr><th>Plan</th><th className="num">Price</th><th>Includes</th><th><span className="sr-only">Action</span></th></tr></thead>
          <tbody>
            {site.billing.plans.map(p => {
              const current = data.active && data.plan === p.id && data.interval === interval
              return (
                <tr key={p.id}>
                  <td><b>{p.name}</b></td>
                  <td className="num">{price(p, interval)} / {interval === 'monthly' ? 'mo' : 'yr'}</td>
                  <td className="small">{p.limits.join(` ${DOT} `)}</td>
                  <td>{current ? <span className="muted">Current</span> :
                    <button className="btn small primary" disabled={busy} onClick={() => choose(p)}>
                      {data.active ? 'Switch' : 'Choose'}<span className="sr-only"> {p.name} {interval}</span></button>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <p className="hint">
          {site.billing.tax_note} Subscriptions renew automatically until cancelled, and you can cancel here at any time.
          {data.active && data.payments_connected && ' Upgrades start straight away, and you pay the prorated difference, which Stripe shows before you confirm. Downgrades and switches to monthly billing start at your next renewal.'}
        </p>
        {data.payments_connected && <p className="hint">Payments are processed securely by Stripe. Card details never reach our servers.</p>}
      </div>
    </div>
  )
}
