/**
 * Cookie / analytics consent.
 *
 * - Only strictly necessary cookies are set without consent (session, and this consent record).
 * - Page visits are counted only after an explicit "Accept"; rejecting is one click and equally prominent.
 * - A browser Global Privacy Control signal is treated as a rejection (CCPA/CPRA).
 * - Consent expires after 6 months or when the cookie policy version changes, then we ask again.
 *
 * The counting itself is in analytics.ts. No outside script is loaded at any point.
 */
import { api } from '../api/client'
import type { Site } from '../api/types'

const COOKIE = 'scm_consent'
const MAX_AGE_DAYS = 180
/** Sent on the window when the visitor makes or changes their choice. */
export const CONSENT_CHANGED = 'scm:consent-changed'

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

/** True if this visitor has agreed to analytics under the current policy and sends no opt-out signal. */
export function analyticsAllowed(site: Site): boolean {
  return readConsent(site.legal_versions.cookies)?.analytics === true && !gpcEnabled()
}

/**
 * Saves the choice in the visitor's own browser and sends the server an anonymous record of it.
 * The server keeps the record only if it matches this cookie, so the cookie is written first.
 */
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
  window.dispatchEvent(new Event(CONSENT_CHANGED))
  return c
}

/** Reopens the cookie banner (footer "Cookie settings" link). */
export const openCookieSettings = () => window.dispatchEvent(new Event('scm:cookie-settings'))
