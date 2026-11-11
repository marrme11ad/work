// Picks the legal page for a #/legal/<page> address.
import CompanyInfo from './CompanyInfo'
import CookiePolicy from './CookiePolicy'
import DataProcessingAddendum from './DataProcessingAddendum'
import PrivacyPolicy from './PrivacyPolicy'
import RefundPolicy from './RefundPolicy'
import Terms from './Terms'

export function LegalPage({ page }: { page: string }) {
  switch (page) {
    case 'privacy': return <PrivacyPolicy />
    case 'terms': return <Terms />
    case 'refunds': return <RefundPolicy />
    case 'cookies': return <CookiePolicy />
    case 'dpa': return <DataProcessingAddendum />
    default: return <CompanyInfo />
  }
}
