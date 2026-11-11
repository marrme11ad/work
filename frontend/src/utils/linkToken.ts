/**
 * Tokens from emailed links: finish sign-up, invitation, password reset, unsubscribe, privacy request.
 *
 * A link looks like https://our-site/#/reset/<token>. The token works like a temporary password, so it
 * must not stay visible in the address bar or be saved in the browser's history. As soon as the page
 * opens, the token is taken out of the address (which becomes #/reset) and kept only in memory, for the
 * one page that needs it. It is sent to the server in the body of a request, never as part of an address.
 *
 * Reloading the page forgets the token. The page then asks the person to open the link from the email again.
 */

/** Pages opened from an emailed link, as they appear in the address before the token. */
const LINK_PAGES = ['finish-signup', 'invite', 'reset', 'unsubscribe', 'privacy-request/verify']

let held: { page: string; token: string } | null = null

/** Returns the route without its token. If there was one, remembers it and removes it from the address bar. */
export function takeLinkToken(route: string): string {
  const page = LINK_PAGES.find(p => route === p || route.startsWith(`${p}/`))
  if (!page) {
    held = null // any other page: the token is no longer needed
    return route
  }
  const token = route.slice(page.length + 1)
  if (token) {
    held = { page, token }
    window.history.replaceState(null, '', `#/${page}`) // same history entry, without the token
  }
  return page
}

/** The token for `page`, or '' if the page wasn't opened from an emailed link (or was reloaded). */
export function linkToken(page: string): string {
  return held?.page === page ? held.token : ''
}
