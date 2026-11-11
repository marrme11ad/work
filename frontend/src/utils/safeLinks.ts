// Checks on addresses that come from outside the app before the browser is pointed at them.
// The server makes the same checks; these are a second line of defence in the browser.

/** The address if it is an ordinary web link (http or https), otherwise undefined. Refuses, for example, "javascript:" links. */
export function webLink(address: string | null | undefined): string | undefined {
  if (!address) return undefined
  try {
    const { protocol } = new URL(address)
    return protocol === 'https:' || protocol === 'http:' ? address : undefined
  } catch {
    return undefined
  }
}

/** True if the address is an HTTPS page on stripe.com, the only place payment pages are hosted. */
export function isStripePage(address: string): boolean {
  try {
    const { protocol, hostname } = new URL(address)
    return protocol === 'https:' && (hostname === 'stripe.com' || hostname.endsWith('.stripe.com'))
  } catch {
    return false
  }
}
