// Terms of Service.
import { useApp } from '../../state/appContext'
import { LegalDocument, Value } from './LegalDocument'

export default function Terms() {
  const { site } = useApp()
  const b = site.business
  const p = site.product_name
  return (
    <LegalDocument title="Terms of Service" version={site.legal_versions.terms}>
      <p>
        These terms are an agreement between <Value v={b.legal_name} /> ("we") and the organization that creates an account ("Customer", "you")
        for the use of {p} (the "Service"). By creating an account or accepting an invitation, you agree to them on behalf of your organization.
      </p>

      <h2>1. Who can use the Service</h2>
      <p>
        The Service is for business use. You must be at least {site.min_age} and authorized to bind your organization. The Customer is
        responsible for its users and for keeping sign-in details secure. If you're a consumer, any rights that the law in your country
        doesn't allow us to exclude still apply.
      </p>

      <h2>2. Subscriptions, renewal and cancellation</h2>
      <ul>
        <li>Plans and prices are listed on the <a href="#/pricing">pricing page</a>. The price you see is the full subscription price, before any sales tax or VAT. There are no setup or hidden fees. Tax is shown before you pay.</li>
        <li><b>Subscriptions renew automatically</b> at the end of each monthly or yearly period, at the then-current price, until you cancel.</li>
        <li>You can <b>cancel at any time</b> in Settings &rarr; Billing, in the same number of steps it took to subscribe. Cancellation takes effect at the end of the current paid period, and you keep access until then.</li>
        <li>We'll give you at least 30 days' notice by email before a price increase. It applies from your next renewal, and you can cancel before then.</li>
        <li>Refunds are covered by our <a href="#/legal/refunds">Refund Policy</a>, which includes a {site.billing.money_back_days}-day money-back guarantee on your first payment.</li>
      </ul>

      <h2>3. Your data</h2>
      <p>
        You own the business data you put into the Service ("Customer Data"). You give us permission to host and process it only to provide,
        secure and support the Service. We act as your processor under our <a href="#/legal/dpa">Data Processing Addendum</a>, which is part
        of these terms. For a signed copy, email <a href={`mailto:${b.privacy_email}`}><Value v={b.privacy_email} /></a>. You confirm you have the right to upload Customer Data and that doing so
        complies with the law, including giving any required notices to people whose information it contains.
      </p>
      <p>
        You can export Customer Data at any time, and delete it or your whole organization in Settings. After a subscription ends, Customer
        Data is kept for 30 days so you can export it, and then deleted.
      </p>

      <h2>4. Forecasts and recommendations</h2>
      <p>
        Forecasts, reorder points, supplier scores and suggested orders are <b>statistical estimates calculated from the data you provide</b>.
        They are not guarantees of future demand, supplier performance or stock levels. Their accuracy depends on the quality and completeness
        of your data. The forecast page shows each forecast's measured historical error. You stay responsible for your purchasing and inventory decisions.
      </p>

      <h2>5. Acceptable use</h2>
      <p>
        Don't misuse the Service. That includes trying to access other customers' data, probing or disrupting its security, uploading malware
        or unlawful content, reselling it without our agreement, or using it to send unsolicited messages. We may suspend accounts that put
        the Service or other customers at risk, and we'll tell you why unless the law prevents it.
      </p>

      <h2>6. Availability and changes</h2>
      <p>
        We work to keep the Service available and secure but don't promise it will be uninterrupted. We may improve or change features. If we
        remove a material feature you pay for, we'll tell you in advance and you can cancel with a prorated refund.
      </p>

      <h2>7. Intellectual property</h2>
      <p>We own the Service and its software. These terms give you a right to use it during your subscription and don't transfer ownership. Feedback you send can be used to improve the Service.</p>

      <h2>8. Warranties and liability</h2>
      <p>
        Apart from what these terms expressly say, the Service is provided "as is", to the extent the law allows. Neither party is liable
        for indirect or consequential losses, or for lost profits or revenue. Each party's total liability under these terms is limited
        to the fees the Customer paid in the 12 months before the claim. These limits don't apply where the law doesn't allow them, for
        example liability for fraud, death or personal injury caused by negligence.
      </p>

      <h2>9. Ending the agreement</h2>
      <p>You can stop at any time by cancelling and deleting your organization. We may end these terms for a serious breach that isn't fixed within 30 days of notice.</p>

      <h2>10. Changes to these terms</h2>
      <p>We'll give at least 30 days' notice of material changes by email or in the app. If you don't agree, you can cancel before they take effect.</p>

      <h2>11. Governing law</h2>
      <p>These terms are governed by <Value v={b.governing_law} />. This doesn't remove protections that the law where you live says can't be excluded.</p>

      <h2>12. Contact</h2>
      <p><Value v={b.legal_name} />, <Value v={b.address} /> &middot; <a href={`mailto:${b.support_email}`}><Value v={b.support_email} /></a></p>
    </LegalDocument>
  )
}
