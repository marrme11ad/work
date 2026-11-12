// Local development only: what the "UI notes" tool (UiNotes.tsx) and its "Edit look" mode (UiEditor.tsx) share:
// the note format, describing a page element, and reading/saving frontend/ui-notes.json through the backend.

export interface ElementInfo {
  tag: string; text: string; classes: string; selector: string; label: string; context: string
  rect: { x: number; y: number; width: number; height: number }
}

/** One element changed in "Edit look": the CSS it should get, and where it was dragged to. */
export interface ElementEdit {
  element: ElementInfo
  /** CSS property -> { from: what it was, to: what it should be }. Colours from the theme are written as var(--name). */
  style: Record<string, { from: string; to: string }>
  move?: { where: 'before' | 'after'; of: ElementInfo }
  hidden?: boolean
}

export interface UiNote {
  id: string; created_at: string; status: 'open' | 'done'; route: string; viewport: string; theme: 'light' | 'dark'
  element: ElementInfo; quick: string[]; comment: string; send?: boolean; done_note?: string
  /** "edit": made in "Edit look"; `edits` and `theme_colours` hold exactly what was changed on screen. */
  kind?: 'note' | 'edit'
  edits?: ElementEdit[]
  /** Theme colour token (for example "--accent") -> new value, for the light and/or dark theme. */
  theme_colours?: { light?: Record<string, string>; dark?: Record<string, string> }
}

export const ROOT_ID = 'ui-notes-root'
const NOTES_URL = '/api/dev/ui-notes'
// X-Requested-With is the header the server's forged-request check expects from our own pages
const HEADERS = { 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' }

export const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 3)}...` : s)
export const squash = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ').trim()

/** True for the tool's own parts, which are never picked, edited or used as a drop place. */
export const isOurs = (t: EventTarget | null) => t instanceof Element && !!t.closest(`#${ROOT_ID}`)

/** A CSS path to the element: tag, id or two classes, and position among siblings, for up to 6 levels. */
function selectorFor(el: Element): string {
  const parts: string[] = []
  let node: Element | null = el
  while (node && node !== document.body && parts.length < 6) {
    let part = node.tagName.toLowerCase()
    if (node.id && node.id !== 'root') { parts.unshift(`${part}#${node.id}`); break }
    const cls = Array.from(node.classList).filter(c => !c.includes(':') && !c.includes('[')).slice(0, 2)
    if (cls.length) part += '.' + cls.join('.')
    const parent: Element | null = node.parentElement
    if (parent) {
      const same = Array.from(parent.children).filter(c => c.tagName === node!.tagName)
      if (same.length > 1) part += `:nth-of-type(${same.indexOf(node) + 1})`
    }
    parts.unshift(part)
    node = parent
  }
  return parts.join(' > ')
}

/** Where the element sits: the page heading and the nearest section or card heading above it on the page. */
function contextFor(el: Element): string {
  const page = squash(document.querySelector('main h1')?.textContent)
  let section = ''
  for (const h of Array.from(document.querySelectorAll('main h2, main h3'))) {
    if (h === el || h.contains(el)) break
    if (h.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) section = squash(h.textContent)
    else break
  }
  return [page, section].filter(Boolean).join(' > ')
}

export function describe(el: Element): ElementInfo {
  const r = el.getBoundingClientRect()
  return {
    tag: el.tagName.toLowerCase(),
    text: clip(squash((el as HTMLElement).innerText ?? el.textContent), 160),
    classes: typeof el.className === 'string' ? clip(el.className, 200) : '',
    selector: selectorFor(el),
    label: squash(el.getAttribute('aria-label')),
    context: contextFor(el),
    rect: { x: Math.round(r.x), y: Math.round(r.y + window.scrollY), width: Math.round(r.width), height: Math.round(r.height) },
  }
}

/** Short name for an element in lists and summaries: <tag> "its text". */
export const shortName = (e: ElementInfo) => `<${e.tag}>${e.text || e.label ? ` "${clip(e.text || e.label, 50)}"` : e.classes ? ` .${e.classes.split(' ')[0]}` : ''}`

/** The fields every note starts with: page, window size and theme. */
export const pageFacts = () => ({
  route: window.location.hash.replace(/^#/, '') || '/',
  viewport: `${window.innerWidth}x${window.innerHeight}`,
  theme: (document.documentElement.classList.contains('dark') ? 'dark' : 'light') as UiNote['theme'],
})

export const newId = () => crypto.randomUUID().slice(0, 8)

export async function loadNotes(): Promise<UiNote[]> {
  const r = await fetch(NOTES_URL, { headers: HEADERS })
  return r.ok ? r.json() : []
}
export async function saveNotes(notes: UiNote[]): Promise<UiNote[]> {
  const r = await fetch(NOTES_URL, { method: 'PUT', headers: HEADERS, body: JSON.stringify(notes) })
  if (!r.ok) throw new Error('Could not save: is the backend running on this computer?')
  return r.json()
}
/** Adds one note to the file (re-reading it first, so notes Claude has just ticked off are kept). */
export async function addNote(note: UiNote): Promise<UiNote[]> {
  return saveNotes([...(await loadNotes()), note])
}
