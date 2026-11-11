// Company information (imprint).
import { useApp } from '../../state/appContext'
import { LegalDocument, Value } from './LegalDocument'

export default function CompanyInfo() {
  const { site } = useApp()
  const b = site.business
  const rows: [string, string][] = [
    ['Legal name', b.legal_name], ['Registered address', b.address], ['Country of incorporation', b.country],
    ['Company number', b.company_number], ['VAT / tax ID', b.vat_number], ['Support email', b.support_email],
    ['Privacy contact', b.privacy_email], ['EU representative', b.eu_representative], ['UK representative', b.uk_representative],
  ]
  if (b.phone) rows.push(['Phone', b.phone])
  return (
    <LegalDocument title="Company information" version={site.legal_versions.terms}>
      <p>{site.product_name} is provided by:</p>
      <table className="kv">
        <tbody>{rows.map(([k, v]) => <tr key={k}><th scope="row">{k}</th><td><Value v={v} /></td></tr>)}</tbody>
      </table>
    </LegalDocument>
  )
}
