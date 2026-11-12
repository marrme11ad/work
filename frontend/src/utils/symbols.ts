// Symbols used in the interface, each with a name.
//
// They are written as escapes (a backslash, "u" and the character's Unicode number) so that every source
// file stays plain ASCII, which copies safely between editors, operating systems and version-control tools.
// In JSX markup the same characters are written as HTML entities instead: &middot; &ndash; &rarr; &hellip;

/** En dash. Stands for "no value" in a table cell, and joins the two ends of a range (2.5 - 4.0). */
export const DASH = '\u2013'
/** Middle dot. Separates short facts on one line. */
export const DOT = '\u00B7'
/** Horizontal ellipsis. Ends text that goes on: a shortened list, a menu prompt, "Uploading...". */
export const ELLIPSIS = '\u2026'
/** Right arrow. Joins a value before and after a change (12 -> 15). */
export const ARROW = '\u2192'
/** Infinity sign. Days of cover when nothing is being sold. */
export const INFINITY = '\u221E'
/** Minus sign, the same width as a plus sign. */
export const MINUS = '\u2212'
/** Small triangles pointing up and down, for rising and falling numbers. */
export const UP = '\u25B2'
export const DOWN = '\u25BC'

/** Small status markers inside badges. They are ordinary text characters, so there is no icon file to load.
 * Page and navigation icons come from Lucide (lucide-react). */
export const ICON = {
  pencil: '\u270E',
  arrowRight: '\u2192',
  check: '\u2713',
  cross: '\u00D7',
  refresh: '\u21BB',       // circular arrow
  triangleUp: '\u25B2',
  dot: '\u00B7',
} as const
