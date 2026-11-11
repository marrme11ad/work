// Refund Policy.
import { useApp } from '../../state/appContext'
import { LegalDocument, Value } from './LegalDocument'

export default function RefundPolicy() {
  const { site } = useApp()
  const b = site.business
  const d = site.billing.money_back_days
  return (
    <LegalDocument title="Refund Policy" version={site.legal_versions.refund}>
      <h2>{d}-day money-back guarantee</h2>
      <p>
        If you're not happy, ask for a refund within <b>{d} days of your first payment</b> on a new subscription, monthly or yearly, and we'll refund that
        payment in full. You don't need to give a reason. This applies once per organization.
      </p>

      <h2>After {d} days</h2>
      <ul>
        <li>You can cancel at any time in Settings &rarr; Billing. You keep access until the end of the period you've paid for, and nothing more is charged.</li>
        <li>We don't refund partly used periods, except where these terms or the law require it.</li>
        <li>Downgrades take effect from your next renewal. Upgrades take effect straight away, and you're charged the prorated difference for the rest of the current period. That amount is shown before you confirm.</li>
      </ul>

      <h2>When we always refund</h2>
      <ul>
        <li>Duplicate charges or billing errors.</li>
        <li>A price increase charged without the 30 days' notice in our Terms.</li>
        <li>A paid feature we remove, prorated from the date it's removed.</li>
      </ul>

      <h2>How to ask</h2>
      <p>
        During the money-back period, an admin can click <b>Cancel and get a full refund</b> in Settings &rarr; Billing. The refund is issued straight away and the
        subscription ends. You can also email <a href={`mailto:${b.support_email}`}><Value v={b.support_email} /></a> from your account's admin email
        address with your organization name. Refunds go back to the original payment method through Stripe and usually arrive within 5&ndash;10 business days,
        depending on your bank.
      </p>

      <h2>Your legal rights</h2>
      <p>This policy doesn't affect any rights you have under consumer protection law where you live.</p>
    </LegalDocument>
  )
}
