// Data Processing Addendum (GDPR Art. 28 terms for business customers).
import { useApp } from '../../state/appContext'
import { LegalDocument, Value } from './LegalDocument'

export default function DataProcessingAddendum() {
  const { site } = useApp()
  const b = site.business
  const a = site.analytics
  const p = site.product_name
  const privacy = <a href={`mailto:${b.privacy_email}`}><Value v={b.privacy_email} /></a>
  return (
    <LegalDocument title="Data Processing Addendum" version={site.legal_versions.dpa}>
      <p>
        This Data Processing Addendum ("DPA") is part of the <a href="#/legal/terms">Terms of Service</a> between <Value v={b.legal_name} /> ("we", "us")
        and the organization that uses {p} (the "Customer", "you"). It applies whenever we process personal data on the Customer's behalf. It's written
        to meet Article 28 of the EU and UK General Data Protection Regulation (GDPR) and the service-provider rules of the California Consumer Privacy
        Act as amended by the CPRA (CCPA). It takes effect when the Customer accepts the Terms, so no separate signature is needed. For a signed copy,
        email {privacy}.
      </p>

      <h2 id="definitions">1. Definitions</h2>
      <ul>
        <li><b>Customer Personal Data</b>: personal data within Customer Data (as defined in the Terms) that we process for the Customer.</li>
        <li><b>Data Protection Laws</b>: the EU GDPR (Regulation (EU) 2016/679), the UK GDPR and Data Protection Act 2018, the CCPA, and any other privacy
          law that applies to the processing.</li>
        <li><b>Sub-processor</b>: another company we engage that processes Customer Personal Data.</li>
        <li><b>SCCs</b>: the Standard Contractual Clauses approved by European Commission Implementing Decision (EU) 2021/914.{' '}
          <b>UK Addendum</b>: the International Data Transfer Addendum to the SCCs issued by the UK Information Commissioner.</li>
        <li>"Controller", "processor", "data subject", "personal data", "personal data breach" and "processing" mean what they mean in the GDPR.
          "Business", "service provider", "contractor", "sell" and "share" mean what they mean in the CCPA.</li>
      </ul>

      <h2 id="roles">2. Roles</h2>
      <ul>
        <li>The Customer is the <b>controller</b> of Customer Personal Data and we are its <b>processor</b>. If the Customer is itself a processor for
          someone else, we are its sub-processor, and the Customer confirms that its controller has authorized our appointment.</li>
        <li>We are an independent controller for the limited account data we use to run our own business: signing users in, securing the Service,
          billing, sending service emails and handling privacy requests. Our <a href="#/legal/privacy">Privacy Policy</a> covers that use, not this DPA.</li>
        <li>The Customer decides what goes into the Service. It's responsible for having a lawful basis for that data and for giving any notices the people
          in it need, for example supplier contacts.</li>
      </ul>

      <h2 id="details">3. Details of the processing</h2>
      <p>Where the SCCs apply, this section is their Annex I.</p>
      <table className="kv">
        <tbody>
          <tr><th scope="row">Subject matter</th><td>Providing the Service: demand forecasting, inventory monitoring, reorder recommendations, supplier
            performance tracking, purchase orders and stock-alert emails.</td></tr>
          <tr><th scope="row">Duration</th><td>The term of the Terms, plus up to 30 days afterwards so the Customer can export its data, then until
            deletion under section 11.</td></tr>
          <tr><th scope="row">Nature of the processing</th><td>Storing, organizing, calculating (forecasts, reorder points, supplier scores), displaying,
            exporting, emailing alerts to the Customer's users, and deleting.</td></tr>
          <tr><th scope="row">Purpose</th><td>Only to provide, secure and support the Service for the Customer, as set out in the Terms and this DPA.</td></tr>
          <tr><th scope="row">Data subjects</th><td>
            <ul>
              <li>The Customer's users: employees and contractors the Customer invites to its organization.</li>
              <li>Contact people at the Customer's suppliers, where the Customer records a supplier contact email.</li>
              <li>Anyone else the Customer chooses to name in its business data, for example a supplier that trades under a person's name, or a person
                mentioned in a purchase order note.</li>
            </ul>
          </td></tr>
          <tr><th scope="row">Personal data</th><td>
            <ul>
              <li><b>Member accounts:</b> name, work email, role (admin, manager or employee), whether the invitation has been accepted, when the
                account was created, and whether stock-alert emails are on.</li>
              <li><b>Member messages:</b> the text a member writes to the organization's managers (a shortage, damage, a delay or a price
                problem), the product, location or order it concerns, a counted quantity if given, who wrote it, who answered and when.
                They are deleted with the organization, and an author's name is removed from them when that account is deleted.</li>
              <li><b>Suppliers:</b> name, country and an optional contact email, along with lead times, minimum order values and costs.</li>
              <li><b>Purchase orders:</b> supplier, location, dates, quantities, costs and an optional free-text note.</li>
              <li><b>Products, sales, inventory and locations:</b> SKUs, product names, categories, prices, stock levels, daily sales quantities, and
                location names and cities. These are business records that normally contain no personal data. Sales are stored as totals per product,
                location and day, with nothing about end customers.</li>
            </ul>
          </td></tr>
          <tr><th scope="row">Sensitive data</th><td>None. The Service has no fields for special-category data, criminal records, government IDs, payment
            card numbers or end-consumer data, and the Customer agrees not to upload any.</td></tr>
          <tr><th scope="row">Frequency</th><td>Continuous, while the Customer uses the Service.</td></tr>
          <tr><th scope="row">Sub-processors</th><td>See section 6.</td></tr>
        </tbody>
      </table>

      <h2 id="instructions">4. The Customer's instructions</h2>
      <p>
        We process Customer Personal Data only on the Customer's documented instructions. Those are the Terms, this DPA, and what the Customer does in the
        Service, such as importing data, inviting users, turning on alerts, exporting and deleting. If a law requires us to process it in another way,
        we'll tell the Customer first unless that law forbids it. If we think an instruction breaks Data Protection Laws, we'll say so straight away, and
        we may hold off on it until the Customer confirms or changes it.
      </p>

      <h2 id="obligations">5. Our obligations</h2>
      <ul>
        <li><b>No other use.</b> We don't use Customer Personal Data for our own purposes, sell it, or use it for advertising. Forecasts and
          recommendations are calculated from each Customer's own data only. We don't combine it with other customers' data or use it to train models.</li>
        <li><b>Confidentiality.</b> Only people who need access to run and support the Service can reach Customer Personal Data, and they are bound by
          confidentiality obligations.</li>
        <li><b>Security.</b> We keep the measures in section 7 in place (GDPR Article 32).</li>
        <li><b>Sub-processors.</b> We engage them only as section 6 allows.</li>
        <li><b>Assistance.</b> Taking into account the nature of the processing and the information we have, we help the Customer answer requests from
          individuals (section 9), and meet its duties on security, breach notification, impact assessments and prior consultation (sections 7, 8 and 10).</li>
        <li><b>Return and deletion.</b> We return and delete data as section 11 describes.</li>
        <li><b>Demonstrating compliance.</b> We provide the information needed to show we meet Article 28, and allow audits under section 12.</li>
        <li><b>Records.</b> We keep a record of our processing activities as a processor (GDPR Article 30(2)).</li>
      </ul>

      <h2 id="subprocessors">6. Sub-processors</h2>
      <p>The Customer gives us general authorization to use sub-processors. These are the ones we use now. Where the SCCs apply, this list is their Annex III.</p>
      <table>
        <thead><tr><th>Sub-processor</th><th>What it does</th><th>Customer Personal Data it receives</th><th>Location</th></tr></thead>
        <tbody>
          <tr><td><Value v={b.hosting_provider} /></td><td>Hosting: runs the Service and stores its databases and backups</td>
            <td>All Customer Personal Data</td><td><Value v="[FILL IN: country or region]" /></td></tr>
          <tr><td><Value v={b.email_provider} /></td><td>Email delivery: invitations, password resets and daily stock-alert emails</td>
            <td>Recipients' names and email addresses, and what alert emails contain (product names, SKUs, locations and stock levels)</td>
            <td><Value v="[FILL IN: country or region]" /></td></tr>
          <tr><td>Stripe, Inc. and its affiliates</td><td>Payments: takes subscription payments on its own checkout and billing pages</td>
            <td>None of the Customer's business data. Stripe receives the billing contact's name, email and billing address, and collects card
              details itself. We store only Stripe's customer and subscription IDs and payment status, and handle this billing data as a controller
              under our Privacy Policy.</td><td><Value v="[FILL IN: e.g. USA, under the EU-US Data Privacy Framework]" /></td></tr>
          {a.enabled && (
            <tr><td>{a.provider}</td><td>Website analytics, only for visitors who accept it</td>
              <td>None. It counts page visits without cookies or IP addresses and never receives Customer Data. It's listed here so the Customer
                can see every third party involved.</td><td><Value v="[FILL IN: check their data policy, e.g. EU]" /></td></tr>
          )}
          <tr><td>Public data services: the GDELT Project, US National Weather Service, Open-Meteo, Nager.Date, Frankfurter (European Central
            Bank rates) and FRED (Federal Reserve Bank of St. Louis)</td><td>Market &amp; location signals: news, weather, public holidays,
            exchange rates and fuel prices</td>
            <td>None. They receive only search terms and map coordinates: the cities and coordinates of the Customer's locations, and its supplier
              countries and currencies. Listed so the Customer can see every third party involved.</td>
            <td><Value v="[FILL IN: check each service's terms and hosting]" /></td></tr>
          {site.signals_ai && (
            <tr><td>Anthropic, PBC</td><td>AI reading of the public news headlines behind news signals; and, only if the Customer's administrator
              turns on &ldquo;AI help with unclear files&rdquo; (off by default), suggesting what the columns of an uploaded file are; and, only if the
              administrator turns on &ldquo;AI answers in the Assistant&rdquo; (off by default), answering questions asked in the Assistant</td>
              <td>News: none, only public headlines and place names. File help: yes. At most 5 sample rows and the column titles of a file the built-in rules could
                not place, with email addresses and phone numbers blanked, so they can still contain Customer Data such as product or supplier names.
                Assistant: yes. The question and a summary of the planning data (products, stock, forecasts, supplier scores, open purchase orders),
                without people's names, email addresses or supplier contact details.</td>
              <td><Value v="[FILL IN: e.g. USA]" /></td></tr>
          )}
        </tbody>
      </table>
      <ul>
        <li><b>Notice of changes.</b> We'll give at least 30 days' notice before a new sub-processor starts processing Customer Personal Data, by email to
          the Customer's admins and by updating this list. If a sub-processor has to be replaced urgently, for example for security or to keep the
          Service running, we may give shorter notice and will tell the Customer as soon as we can.</li>
        <li><b>Objections.</b> Within the notice period the Customer may object on reasonable data protection grounds. We'll then work with the Customer
          to find a reasonable solution. If we can't, the Customer may end the affected Service and get a prorated refund of any fees paid in advance for
          the time after it ends.</li>
        <li><b>Same protections.</b> Each sub-processor is bound by a written contract with data protection obligations at least as protective as this
          DPA, as far as they apply to its service. We remain responsible to the Customer for how it performs them.</li>
      </ul>

      <h2 id="security">7. Security measures</h2>
      <p>Where the SCCs apply, this section is their Annex II. It describes what the Service does today.</p>
      <table>
        <thead><tr><th>Area</th><th>Measures</th></tr></thead>
        <tbody>
          <tr><td>Passwords</td><td>Stored only as salted scrypt hashes, never in readable form. They must be at least 10 characters with upper- and
            lower-case letters and a number. Deleting an account or an organization needs the password.</td></tr>
          <tr><td>Sessions and one-time links</td><td>Sign-in sessions and one-time links (sign-up, invitations, password resets, privacy-request
            confirmations) use random tokens that are stored only as SHA-256 hashes. Links work once, and asking for a new one cancels the old one.
            Sessions expire after 14 days, invitations after 72 hours, sign-up links after 24 hours and password resets after 1 hour. An account
            becomes active only after its owner opens the link sent to its email address. Page scripts can't read the session cookie, and browsers
            don't send it with other sites' forms or background requests. Sign-in attempts, emailed links and outgoing emails are rate-limited.</td></tr>
          <tr><td>Access by role</td><td>Every request is checked on the server against the user's role. Only admins can change roles, invite managers or admins, import data, manage billing, and export or delete the
            organization. Managers can invite and remove employees and manage purchase orders and stock; employees can view data and send messages.</td></tr>
          <tr><td>Separation between customers</td><td>Each organization's business data is kept in its own database file. Each request opens only the
            signed-in user's organization file, so one customer's queries can't reach another's data. Deleting an organization removes its file.</td></tr>
          <tr><td>Web application protections</td><td>Changes through the API need a request header that other websites can't send, which blocks
            cross-site request forgery (CSRF). A Content Security Policy only allows scripts from our own site: no third-party script is loaded,
            not even for analytics.
            Other sites can't frame the Service, and API responses aren't cached.</td></tr>
          <tr><td>Encryption in transit</td><td>All connections use HTTPS, and browsers are told to use only HTTPS (HSTS).</td></tr>
          <tr><td>Encryption at rest</td><td><Value v="[FILL IN: e.g. encrypted disks and backups at your hosting provider. The application doesn't encrypt its database files itself.]" /></td></tr>
          <tr><td>Data minimization</td><td>The application database stores no IP addresses, device data, phone numbers or postal addresses. Hosting
            access logs, which contain IP addresses, are kept for no more than 30 days.</td></tr>
          <tr><td>Backups</td><td><Value v="[FILL IN: how often backups run, where they're stored, and that they're overwritten within e.g. 35 days]" /></td></tr>
          <tr><td>People and operations</td><td><Value v="[FILL IN: who has production access, multi-factor authentication on hosting and email accounts, how access is removed when someone leaves, how security updates are applied]" /></td></tr>
        </tbody>
      </table>
      <p>We may update these measures as technology changes, but we won't lower the overall level of protection.</p>

      <h2 id="breaches">8. Personal data breaches</h2>
      <p>
        If we become aware of a personal data breach affecting Customer Personal Data, we'll tell the Customer without undue delay, and no later
        than <Value v="[FILL IN: e.g. 48] hours" /> after we become aware of it. We'll email the Customer's admins with what we know of:
      </p>
      <ul>
        <li>what happened, and the categories and approximate number of people and records affected;</li>
        <li>the likely consequences;</li>
        <li>what we've done, or plan to do, to deal with it and limit its effects;</li>
        <li>who to contact for more information.</li>
      </ul>
      <p>
        If we don't have all the facts at first, we'll send them as we learn them. We'll help the Customer notify supervisory authorities and the people
        affected where it has to. Telling the Customer about a breach isn't an admission of fault.
      </p>

      <h2 id="requests">9. Requests from individuals</h2>
      <p>The Customer can handle most requests itself in the Service:</p>
      <ul>
        <li><b>Access and portability:</b> each user can download their own data in Settings &rarr; Privacy & data. Admins can export all of the
          organization's data, including its member list, as JSON in Settings &rarr; Organization.</li>
        <li><b>Correction:</b> users can change their name in Settings &rarr; Profile & email. Admins can change roles, and correct supplier and other
          business records by importing updated data.</li>
        <li><b>Deletion:</b> users can delete their own account in Settings &rarr; Privacy & data. Admins can remove members, replace business data by
          importing it again, and delete the whole organization. Deletion takes effect immediately.</li>
      </ul>
      <p>
        Where the Customer can't do something itself, we'll help. Our operator tools can export or erase a person's account data on request
        (<code>python -m app.admin export-user</code> and <code>delete-user</code>). If someone asks us directly about Customer Personal Data, we'll
        promptly pass the request to the Customer where we can identify it, and we won't answer it ourselves unless the Customer asks us to or the
        law requires it.
      </p>

      <h2 id="assistance">10. Impact assessments and authorities</h2>
      <p>
        We'll give the Customer reasonable information and help for data protection impact assessments, and for any prior consultation with a
        supervisory authority, that relate to the Service. We'll cooperate with supervisory authorities as Data Protection Laws require.
      </p>

      <h2 id="deletion">11. Return and deletion</h2>
      <ul>
        <li><b>Return:</b> the Customer can export all its data at any time in Settings &rarr; Organization &rarr; Export all data.</li>
        <li><b>During the subscription:</b> when an admin deletes the organization, its database file, member accounts, sessions and links are
          deleted immediately.</li>
        <li><b>When the subscription ends:</b> we keep Customer Data for 30 days so the Customer can export it, and then delete it.</li>
        <li><b>Backups:</b> deleted data stays in backups until they're overwritten, within <Value v="[FILL IN: e.g. 35] days" />. Until then it's kept
          secure and isn't used.</li>
        <li>We keep data longer only where the law requires it, and then only for that purpose. We'll confirm deletion in writing on request.</li>
      </ul>

      <h2 id="audits">12. Audits</h2>
      <p>
        On request, we'll give the Customer the information it reasonably needs to check that we meet this DPA. That includes this document, written
        answers to a reasonable security questionnaire once a year, and our sub-processors' certifications or audit reports where they publish them.
      </p>
      <p>
        If that isn't enough, or a supervisory authority requires it, the Customer or an independent auditor it appoints may audit our compliance. The
        auditor must be bound by confidentiality and must not be our competitor. The Customer must give at least 30 days' written notice. Audits happen
        during business hours, no more than once in any 12 months unless there has been a personal data breach or an authority requires one, and
        never give access to other customers' data. The Customer pays its own audit costs.
      </p>

      <h2 id="transfers">13. International transfers</h2>
      <p>
        Customer Personal Data is hosted in <Value v="[FILL IN: hosting region, e.g. the EU (Ireland)]" />. We and our sub-processors transfer it out of
        the EU/EEA or the UK only with a lawful transfer mechanism:
      </p>
      <ul>
        <li><b>Adequacy:</b> where the destination has an adequacy decision. That includes recipients certified under the EU-US Data Privacy Framework
          and its UK Extension.</li>
        <li><b>EU SCCs:</b> otherwise, for transfers from the EU/EEA, the SCCs are incorporated into this DPA by reference. <b>Module 2</b>{' '}
          (controller to processor) applies where the Customer is a controller, and <b>Module 3</b> (processor to processor) where it is a processor.
          The Customer is the data exporter and we are the data importer. For the SCCs:
          <ul>
            <li>Clause 7 (docking clause) applies.</li>
            <li>Clause 9: Option 2 (general written authorization), with the notice period in section 6.</li>
            <li>Clause 11: the optional wording doesn't apply.</li>
            <li>Clause 13: the competent supervisory authority is the one Clause 13(a) points to, based on where the Customer is established or where
              its EU representative is.</li>
            <li>Clauses 17 and 18: the law and courts of <Value v="[FILL IN: an EU member state, e.g. Ireland]" />.</li>
            <li>Annexes I, II and III are sections 3, 7 and 6 of this DPA.</li>
          </ul>
        </li>
        <li><b>UK Addendum:</b> for transfers from the UK, the UK Addendum (version B1.0) applies to those SCCs. Table 1 is completed with the parties'
          details from the Terms, Table 2 with the modules and options above, and Table 3 with sections 3, 6 and 7 of this DPA. For Table 4,{' '}
          <Value v="[FILL IN: the importer, the exporter, or neither party]" /> may end the UK Addendum as its Section 19 allows.</li>
        <li><b>Onward transfers:</b> when a sub-processor receives Customer Personal Data outside the EU/EEA or UK, we put the SCCs (Module 3) or
          another valid mechanism in place with it.</li>
      </ul>
      <p>
        If a public authority asks us for Customer Personal Data, we'll tell the Customer unless the law forbids it, and we'll challenge requests we
        believe are unlawful. We'll give the Customer the information it reasonably needs for its transfer risk assessment.
      </p>

      <h2 id="ccpa">14. California and other US state laws</h2>
      <p>
        Under the CCPA we are the Customer's <b>service provider</b>, and where it applies, its contractor. The Customer discloses personal information
        to us only for the limited and specified business purpose of providing the Service described in the Terms and section 3. We will not:
      </p>
      <ul>
        <li>sell or share it, including for cross-context behavioral advertising;</li>
        <li>keep, use or disclose it for any purpose other than that business purpose, including any other commercial purpose, or outside our direct
          business relationship with the Customer;</li>
        <li>combine it with personal information we receive from anyone else or collect ourselves, except as the CCPA regulations allow.</li>
      </ul>
      <p>
        We'll comply with the CCPA obligations that apply to us and give this information the level of privacy protection the CCPA requires. We'll tell
        the Customer if we can no longer meet those obligations. The Customer may take reasonable and appropriate steps to make sure we use the
        information in line with its CCPA obligations, including the audits in section 12, and to stop and remediate any unauthorized use. We pass these
        restrictions on to our sub-processors by contract. We certify that we understand them and will comply with them.
      </p>
      <p>
        Under other US state privacy laws, such as those of Virginia, Colorado, Connecticut, Texas and Oregon, we are the Customer's <b>processor</b>.
        This DPA sets out the instructions, confidentiality, deletion, assistance, sub-processor and audit terms those laws require.
      </p>

      <h2 id="general">15. Liability, precedence and changes</h2>
      <ul>
        <li>Each party's liability under this DPA is subject to the limits in the Terms, except where Data Protection Laws or the SCCs don't allow that.</li>
        <li>If this DPA conflicts with the Terms on personal data, this DPA prevails. If it conflicts with the SCCs or the UK Addendum, they prevail.</li>
        <li>This DPA lasts for as long as we process Customer Personal Data.</li>
        <li>We may update this DPA to reflect changes in the law or the Service. We'll give at least 30 days' notice of material changes, as the Terms
          describe, and no change will lower the protection Data Protection Laws require.</li>
      </ul>

      <h2 id="contact">16. Contact</h2>
      <p><Value v={b.legal_name} />, <Value v={b.address} /> &middot; {privacy}</p>
      <p>EU representative: <Value v={b.eu_representative} />. UK representative: <Value v={b.uk_representative} />.</p>
    </LegalDocument>
  )
}
