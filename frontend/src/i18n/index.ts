// Language: English (the source language of the code), Russian and Spanish.
//
// How it works: the pages are written in English. When another language is chosen, a translator watches the
// page (a MutationObserver) and replaces every piece of English text it knows (text, and the placeholder, title,
// aria-label and alt attributes) with the translation from i18n/dict.ts, or from a pattern in i18n/patterns.ts
// for text with numbers in it. Anything it doesn't know, such as product or supplier names from your data,
// stays as it is. Dates and numbers are formatted for the chosen language (utils/format.ts).
//
// The choice is kept in this browser's local storage (key "scm_lang"), never sent to us except as a hint for
// AI answers, and listed in the Cookie Policy. Changing it reloads the page.
import { DICT } from './dict'
import { PATTERNS } from './patterns'

export type Lang = 'en' | 'ru' | 'es'
export const LANGS: { code: Lang; label: string; short: string }[] = [
  { code: 'en', label: 'English', short: 'EN' },
  { code: 'ru', label: 'Русский', short: 'RU' },
  { code: 'es', label: 'Español', short: 'ES' },
]
const KEY = 'scm_lang'

/** Our own code for a language we have, or null. It returns the code from LANGS, never the value it was given,
 *  so nothing from outside the code can reach local storage. */
function known(code: unknown): Lang | null {
  return LANGS.find(l => l.code === code)?.code ?? null
}

function detect(): Lang {
  try {
    const saved = known(localStorage.getItem(KEY))
    if (saved) return saved
  } catch { /* storage blocked */ }
  return known((navigator.language || 'en').slice(0, 2).toLowerCase()) ?? 'en'
}

export const LANG: Lang = detect()
/** For dates and numbers. */
export const LOCALE = LANG === 'ru' ? 'ru-RU' : LANG === 'es' ? 'es-ES' : 'en-US'

export function setLang(lang: Lang) {
  // `lang` comes from a <select> on the page, so it is checked here: TypeScript's type isn't checked at run time
  const code = known(lang)
  if (!code) return
  try { localStorage.setItem(KEY, code) } catch { /* storage blocked: lasts until reload */ }
  window.location.reload()
}

const INDEX = LANG === 'ru' ? 0 : 1
const SPACE = /\s+/g

/** The translation of an English string, or the string itself when there is none (or the language is English). */
export function t(text: string): string {
  if (LANG === 'en' || !text) return text
  const key = text.replace(SPACE, ' ').trim()
  if (!key) return text
  const hit = DICT[key]
  let out: string | undefined = hit?.[INDEX]
  if (out === undefined) {
    for (const p of PATTERNS) {
      const m = p.re.exec(key)
      if (m) { out = p.to[INDEX](m, t); break }
    }
  }
  if (out === undefined) return text
  // keep the spaces around the text, which separate it from neighbouring elements
  // (trimStart/trimEnd remove exactly what \s matches, in linear time; a /\s*$/ search is quadratic on long runs of spaces)
  const lead = text.slice(0, text.length - text.trimStart().length), trail = text.slice(text.trimEnd().length)
  return lead + out + trail
}

const ATTRS = ['placeholder', 'title', 'aria-label', 'alt'] as const
const SKIP = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'CODE'])
// Text we wrote ourselves, so the observer doesn't translate a translation
const written = new WeakMap<Node, string>()

function translateText(node: Text) {
  const value = node.nodeValue ?? ''
  if (written.get(node) === value) return
  const parent = node.parentElement
  if (!parent || SKIP.has(parent.tagName) || parent.closest('[data-no-translate], [contenteditable=true]')) return
  const out = t(value)
  if (out !== value) { written.set(node, out); node.nodeValue = out }
}

function translateAttrs(el: Element) {
  if (el.closest('[data-no-translate]')) return
  for (const name of ATTRS) {
    const value = el.getAttribute(name)
    if (value) {
      const out = t(value)
      if (out !== value) el.setAttribute(name, out)
    }
  }
}

function translateTree(root: Node) {
  if (root.nodeType === Node.TEXT_NODE) { translateText(root as Text); return }
  if (root.nodeType !== Node.ELEMENT_NODE && root.nodeType !== Node.DOCUMENT_NODE) return
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT)
  let n: Node | null = walker.currentNode
  while (n) {
    if (n.nodeType === Node.TEXT_NODE) translateText(n as Text)
    else if (n.nodeType === Node.ELEMENT_NODE) translateAttrs(n as Element)
    n = walker.nextNode()
  }
}

/** Call once at start-up. Translates the page now and whenever it changes. */
export function startTranslation() {
  document.documentElement.lang = LANG
  if (LANG === 'en') return
  // Confirmation dialogs are drawn by the browser, outside the page, so their text is translated here
  const confirmIn = window.confirm.bind(window)
  window.confirm = (message?: string) => confirmIn(message == null ? message : t(message))
  translateTree(document.documentElement)
  new MutationObserver(mutations => {
    for (const m of mutations) {
      if (m.type === 'characterData') translateText(m.target as Text)
      else if (m.type === 'attributes') translateAttrs(m.target as Element)
      else m.addedNodes.forEach(translateTree)
    }
  }).observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: [...ATTRS] })
}
