// Banner shown during a demo session.
import { api } from '../api/client'
import { addressFor } from '../lib/areas'

/** Shown on every page of a demo session. Ending the demo deletes its sample company straight away. */
export default function DemoBanner() {
  const end = async (next: string) => {
    await api.post('/auth/logout')
    window.location.assign(addressFor(next, 'web')) // signed out, so on to the website
  }
  return (
    <div className="demo-banner" role="region" aria-label="Demo">
      <span><b>Demo:</b> you're exploring a sample company. You can also <a href="#/settings/import">upload your own files</a> to
        see them in the app. Everything stays private and is deleted within 24 hours. Email, billing and team invites are turned off.</span>
      <span className="demo-actions">
        <button className="btn primary small" onClick={() => end('signup')}>Create your own account</button>
        <button className="btn small" onClick={() => end('')}>End demo</button>
      </span>
    </div>
  )
}
