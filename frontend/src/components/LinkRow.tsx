// Clickable table row; the link inside it is the keyboard path.
import type { ReactNode } from 'react'

/** Table row that navigates on click; the `href` link inside it is the keyboard/screen-reader path. */
export function LinkRow({ href, children }: { href: string; children: ReactNode }) {
  return (
    <tr className="clickable" onClick={e => {
      if ((e.target as HTMLElement).closest('a, button, input, select')) return
      window.location.hash = href.replace(/^#/, '')
    }}>{children}</tr>
  )
}
