// Privacy Policy.
import { useApp } from '../../state/appContext'
import { LegalDocument, Value } from './LegalDocument'

export default function PrivacyPolicy() {
  const { site } = useApp()
  const b = site.business
  const p = site.product_name
  return (
    <LegalDocument title="Privacy Policy" version={site.legal_versions.privacy}>
      <p>
        This policy explains how <Value v={b.legal_name} /> ("we", "us") handles personal information in {p} (the "Service")
        and on this website. It's written to meet the EU and UK General Data Protection Regulation (GDPR), and US state
        privacy laws including the California Consumer Privacy Act as amended by the CPRA (CCPA).
      </p>

      <h2 id="who">1. Who we are</h2>
      <p>
        <Value v={b.legal_name} />, <Value v={b.address} />, company number <Value v={b.company_number} />. Privacy contact:{' '}
        <a href={`mailto:${b.privacy_email}`}><Value v={b.privacy_email} /></a>.
      </p>
      <p>EU representative: <Value v={b.eu_representative} />. UK representative: <Value v={b.uk_representative} />.</p>

      <h2 id="roles">2. Our two roles</h2>
      <ul>
        <li><b>Controller</b> for account information (people who sign up or are invited), website visitors, emails we send and privacy requests.</li>
        <li><b>Processor</b> for the business data our customers put into the Service (products, sales, stock, suppliers, purchase orders). The customer
          organization is the controller of that data and we process it only on its instructions, under our <a href="#/legal/terms">Terms of Service</a> and{' '}
          <a href="#/legal/dpa">Data Processing Addendum</a>.
          If your information is in a customer's data (for example as a supplier contact), please contact that customer first.</li>
      </ul>

      <h2 id="collect">3. What we collect</h2>
      <table>
        <thead><tr><th>Category</th><th>Details</th><th>Source</th></tr></thead>
        <tbody>
          <tr><td>Account information</td><td>Name, work email, company name, role, password (stored only as a one-way hash)</td><td>You, or the admin who invited you</td></tr>
          <tr><td>Consent records</td><td>Which document or choice you agreed to, the version and the date. No IP address or device data.</td><td>You</td></tr>
          <tr><td>Email preferences</td><td>Whether daily stock alerts are on</td><td>You</td></tr>
          <tr><td>Business data (as processor)</td><td>Products, sales, inventory, suppliers and purchase orders, including any supplier contact emails a customer chooses to add</td><td>Customer organizations</td></tr>
          <tr><td>Analytics (only with consent)</td><td>The name of the page visited (never its full address), and the browser, operating system, device type and country that {site.analytics.provider} works out
            from the request. No referring site is passed on. {site.analytics.provider} does not use cookies or store IP addresses.</td><td>Your browser</td></tr>
          <tr><td>Security logs</td><td>Our hosting infrastructure records IP addresses and request times to protect the Service. Kept for no more than 30 days.</td><td>Your browser</td></tr>
          <tr><td>Privacy requests</td><td>Your email address, the type of request and anything you write in it</td><td>You</td></tr>
          <tr><td>Billing (paying customers)</td><td>We store only Stripe's customer and subscription IDs, your plan, renewal date and whether the last payment succeeded.
            Stripe collects the billing contact's name, email, billing address and payment details on its own checkout page.</td><td>You, via Stripe</td></tr>
        </tbody>
      </table>
      <p>
        We deliberately don't collect phone numbers, home addresses, dates of birth, government IDs or special-category data.
        Card and bank details never reach our servers: payments are handled by Stripe, which processes them under its own
        security standards (PCI DSS Level 1).
      </p>

      <h2 id="use">4. Why we use it and our legal bases (GDPR)</h2>
      <table>
        <thead><tr><th>Purpose</th><th>Legal basis</th></tr></thead>
        <tbody>
          <tr><td>Create and secure your account, provide the Service, send account emails (invitations, password resets)</td><td>Contract</td></tr>
          <tr><td>Send daily stock alert emails (you can turn them off at any time)</td><td>Contract; legitimate interests in providing useful service notifications</td></tr>
          <tr><td>Process customers' business data</td><td>On the customer's instructions (we are processor)</td></tr>
          <tr><td>Count anonymous page visits to improve the product</td><td>Consent</td></tr>
          <tr><td>Prevent abuse and keep the Service secure</td><td>Legitimate interests</td></tr>
          <tr><td>Keep records of consents and handle privacy requests</td><td>Legal obligation</td></tr>
        </tbody>
      </table>
      <p>We don't send marketing emails, show advertising, or make automated decisions about people that have legal or similarly significant effects. Reorder recommendations are about stock, not individuals.</p>

      <h2 id="share">5. Who we share it with</h2>
      <ul>
        <li>Hosting: <Value v={b.hosting_provider} /></li>
        <li>Email delivery: <Value v={b.email_provider} /></li>
        <li>Payments: Stripe, Inc. and its affiliates (<a href="https://stripe.com/privacy" rel="noopener noreferrer" target="_blank">Stripe's privacy policy</a>).
          When you pay, you're taken to Stripe's checkout and billing pages, which use Stripe's own cookies under Stripe's policy.</li>
        <li>Analytics, only if you consent: {site.analytics.provider} (<a href={site.analytics.privacy_url} rel="noopener noreferrer" target="_blank">their data policy</a>)</li>
        <li>Anthropic, PBC, only if an administrator of your organization turns on &ldquo;AI help with unclear files&rdquo; in Settings &gt; Data import (off by default).
          When a file you upload is one our built-in rules can't place, the column titles and at most 5 sample rows of that file are sent to Anthropic
          to suggest what each column is. Email addresses and phone numbers in those rows are blanked first. Nothing else from your data is sent.</li>
        <li>Anthropic, PBC, only if an administrator of your organization turns on &ldquo;AI answers in the Assistant&rdquo; in Settings &gt; Organization
          (off by default; on in the demo while it holds only the sample company). Each question asked in the Assistant is sent to Anthropic with the last few
          messages of the conversation and a summary of your organization's planning data (stock, forecasts, supplier scores, open purchase orders) so it
          can write the answer. People's names, email addresses and supplier contact details are not included.</li>
        <li>Professional advisers, authorities when the law requires it, or a buyer if our business is sold (they must keep this policy's protections).</li>
      </ul>
      <p><b>We do not sell personal information, and we do not share it for cross-context behavioral advertising.</b></p>

      <h2 id="transfers">6. International transfers</h2>
      <p>
        If personal data moves out of the EU/EEA or UK, we rely on an adequacy decision (including the EU-US Data Privacy Framework where the recipient
        is certified), or on the European Commission's Standard Contractual Clauses and the UK International Data Transfer Addendum.
        Contact us for a copy.
      </p>

      <h2 id="retention">7. How long we keep it</h2>
      <table>
        <thead><tr><th>Data</th><th>Kept for</th></tr></thead>
        <tbody>
          <tr><td>Account information</td><td>While the account exists. Deleted immediately when you delete your account or your organization is deleted.</td></tr>
          <tr><td>Business data</td><td>Until the customer deletes it or the organization, or 30 days after the subscription ends</td></tr>
          <tr><td>Billing records</td><td>Stripe IDs and plan details: deleted with the organization. Invoices and payment records stay in our Stripe
            account for as long as tax and accounting law requires (<Value v="[FILL IN: e.g. 7 years]" />), even after an organization is deleted.</td></tr>
          <tr><td>Sign-in sessions</td><td>14 days</td></tr>
          <tr><td>Demo sessions</td><td>24 hours, or until you click End demo. The demo company and everything done in it are then deleted.
            A demo collects no name, email or other details about you.</td></tr>
          <tr><td>Password reset / invitation / sign-up links</td><td>1 hour / 72 hours / 24 hours</td></tr>
          <tr><td>Sign-ups that were never finished</td><td>If you ask to create an account but don't open the emailed link, the name, company
            and email address you entered are deleted after 2 days.</td></tr>
          <tr><td>Consent records</td><td>For as long as we need to show consent was given. Unlinked from your identity when your account is deleted.</td></tr>
          <tr><td>Privacy requests</td><td>24 months after we complete them. Unconfirmed requests: 30 days.</td></tr>
          <tr><td>Backups</td><td>Overwritten within <Value v="[FILL IN: e.g. 35] days" /></td></tr>
        </tbody>
      </table>

      <h2 id="rights">8. Your rights</h2>
      <p>Depending on where you live, you can ask to:</p>
      <ul>
        <li>access your personal data and get a copy in a portable format;</li>
        <li>correct inaccurate data;</li>
        <li>delete your data;</li>
        <li>restrict or object to how we use it;</li>
        <li>withdraw consent at any time (this doesn't affect what we did before you withdrew);</li>
        <li>opt out of the sale or sharing of personal information (we don't sell or share it), and limit the use of sensitive personal information
          (we use your password only to sign you in).</li>
      </ul>
      <p>How to use these rights:</p>
      <ul>
        <li><b>In the app:</b> Settings &rarr; Privacy & data lets you download your data and delete your account. Admins can export or delete the whole organization.</li>
        <li><b>Online form:</b> <a href="#/privacy-request">submit a privacy request</a>. We'll email you a link to confirm it's you.</li>
        <li><b>Email:</b> <a href={`mailto:${b.privacy_email}`}><Value v={b.privacy_email} /></a></li>
      </ul>
      <p>
        We reply within one month (GDPR) or 45 days (CCPA). We may need to confirm your identity first. California residents may use an authorized
        agent. We won't treat you differently for using your rights. We honor the Global Privacy Control browser signal as an opt-out.
        You can also complain to your data protection authority. In the UK that's the Information Commissioner's Office (ico.org.uk), and in the EU it's
        the authority in your country.
      </p>

      <h3>California disclosures</h3>
      <p>
        In the last 12 months we collected these categories: identifiers (name, email); professional information (company, role);
        internet activity (analytics, only with consent); and account login credentials (sensitive personal information, used only for sign-in).
        Sources and purposes are described above. We have not sold or shared personal information.
      </p>

      <h2 id="children">9. Children</h2>
      <p>
        The Service is for businesses and people aged {site.min_age} or over. It isn't directed at children, and everyone must confirm they're
        at least {site.min_age} when they sign up or accept an invitation. We don't knowingly collect personal information from anyone under {site.min_age},
        including children under 13 (COPPA) or under 16 (GDPR). If you believe a child has given us information, contact us and we'll delete it.
      </p>

      <h2 id="security">10. Security</h2>
      <p>
        Passwords are stored as salted scrypt hashes. Sign-in cookies can't be read by page scripts. Each customer's business data is kept in a
        separate database. Access is limited by role, and connections are encrypted in transit (HTTPS). No system is perfectly secure.
        If a breach affects your data, we'll notify you and the authorities as the law requires.
      </p>

      <h2 id="changes">11. Changes</h2>
      <p>We'll update the effective date above when this policy changes, and we'll tell account holders by email or in the app before material changes take effect.</p>

      <h2 id="contact">12. Contact</h2>
      <p><Value v={b.legal_name} />, <Value v={b.address} /> &middot; <a href={`mailto:${b.privacy_email}`}><Value v={b.privacy_email} /></a></p>
    </LegalDocument>
  )
}
