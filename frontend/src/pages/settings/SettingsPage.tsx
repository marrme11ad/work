// Settings page: tabs shown according to the user's role.
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import BillingTab from './BillingTab'
import DataImportTab from './DataImportTab'
import LocationsTab from './LocationsTab'
import OrganizationTab from './OrganizationTab'
import PrivacyTab from './PrivacyTab'
import ProfileTab from './ProfileTab'
import TeamTab from './TeamTab'

const TABS = [
  { id: 'profile', label: 'Profile & email' },
  { id: 'privacy', label: 'Privacy & data' },
  { id: 'team', label: 'Team', perm: 'manageTeam' },
  { id: 'billing', label: 'Billing', perm: 'manageBilling' },
  { id: 'locations', label: 'Locations', perm: 'manageLocations', demo: true },
  { id: 'import', label: 'Data import', perm: 'importData', demo: true },
  { id: 'organization', label: 'Organization', perm: 'manageOrg' },
]

export default function SettingsPage({ tab }: { tab: string | null }) {
  const { user, go } = useApp()
  const tabs = TABS.filter(t => (!t.perm || can(user, t.perm)) && (!user!.is_demo || t.demo))
  const active = tabs.find(t => t.id === tab)?.id ?? tabs[0].id
  return (
    <>
      <div className="page-head"><div><h1>Settings</h1><p className="sub">{user!.org_name}</p></div></div>
      <nav className="tabs" aria-label="Settings sections">
        {tabs.map(t => (
          <a key={t.id} href={`#/settings/${t.id}`} aria-current={active === t.id ? 'page' : undefined}
             className={active === t.id ? 'active' : ''} onClick={e => { e.preventDefault(); go(`settings/${t.id}`) }}>{t.label}</a>
        ))}
      </nav>
      {!!user!.is_demo && <div className="notice">In the demo you can import your own files and change where the locations are. Profile, team, billing and organization settings are available once you create an account.</div>}
      {active === 'profile' && <ProfileTab />}
      {active === 'privacy' && <PrivacyTab />}
      {active === 'team' && <TeamTab />}
      {active === 'billing' && <BillingTab />}
      {active === 'locations' && <LocationsTab />}
      {active === 'import' && <DataImportTab />}
      {active === 'organization' && <OrganizationTab />}
    </>
  )
}
