/**
 * Cookie / analytics consent.
 *
 * - Only strictly necessary cookies are set without consent (session, and this consent record).
 * - Analytics loads only after an explicit "Accept"; rejecting is one click and equally prominent.
 * - A browser Global Privacy Control signal is treated as a rejection (CCPA/CPRA).
 * - Consent expires after 6 months or when the cookie policy version changes, then we ask again.
 */
import { api } from '../api/client'
import type { Site } from '../api/types'

const COOKIE = 'scm_consent'
const MAX_AGE_DAYS = 180

export interface Consent { v: string; analytics: boolean; id: string; ts: string }

export function readConsent(version: string): Consent | null {
  try {
    const raw = document.cookie.split('; ').find(c => c.startsWith(`${COOKIE}=`))
    if (!raw) return null
    const c = JSON.parse(decodeURIComponent(raw.slice(COOKIE.length + 1))) as Consent
    return c.v === version ? c : null
  } catch {
    return null
  }
}

export function gpcEnabled(): boolean {
  return (navigator as Navigator & { globalPrivacyControl?: boolean }).globalPrivacyControl === true
}

export function saveConsent(site: Site, analytics: boolean): Consent {
  const prev = readConsent(site.legal_versions.cookies)
  const c: Consent = {
    v: site.legal_versions.cookies,
    analytics,
    id: prev?.id ?? crypto.randomUUID(),
    ts: new Date().toISOString(),
  }
  const secure = location.protocol === 'https:' ? '; Secure' : ''
  document.cookie = `${COOKIE}=${encodeURIComponent(JSON.stringify(c))}; Max-Age=${MAX_AGE_DAYS * 86400}; Path=/; SameSite=Lax${secure}`
  api.post('/consent/cookies', { consent_id: c.id, analytics, version: c.v }).catch(() => {})
  if (!analytics && document.getElementById('analytics-script')) location.reload() // unload an already-running script
  else applyConsent(site, c)
  return c
}

export function applyConsent(site: Site, c: Consent | null): void {
  const a = site.analytics
  if (!a.enabled || !a.domain || !c?.analytics || gpcEnabled()) return
  if (document.getElementById('analytics-script')) return
  const s = document.createElement('script')
  s.id = 'analytics-script'
  s.defer = true
  s.src = a.script_src
  s.dataset.domain = a.domain
  document.head.appendChild(s)
}

/** Reopens the cookie banner (footer "Cookie settings" link). */
export const openCookieSettings = () => window.dispatchEvent(new Event('scm:cookie-settings'))
