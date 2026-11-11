// Banner shown during a demo session.
import { api } from '../api/client'

/** Shown on every page of a demo session. Ending the demo deletes its sample company straight away. */
export default function DemoBanner() {
  const end = async (next: string) => {
    await api.post('/auth/logout')
    window.dispatchEvent(new Event('scm:signed-out'))
    window.location.hash = `/${next}`
  }
  return (
    <div className="demo-banner" role="region" aria-label="Demo">
      <span><b>Demo:</b> you're exploring a sample company. Your changes are private and deleted within 24 hours.
        Email, billing, team invites and data import are turned off.</span>
      <span className="demo-actions">
        <button className="btn primary small" onClick={() => end('signup')}>Create your own account</button>
        <button className="btn small" onClick={() => end('')}>End demo</button>
      </span>
    </div>
  )
}
