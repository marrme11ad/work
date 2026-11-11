/**
 * Shown by pages that are opened from an emailed link when they have no link to work with:
 * the page was reloaded, or its address was typed in by hand (see utils/linkToken.ts).
 */
export default function OpenLinkAgain() {
  return (
    <p role="status">
      To keep your link private, this page forgets it when it is reloaded. Please open the link from your email again.
    </p>
  )
}
