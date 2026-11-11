// Symbols used in the interface, each with a name.
//
// They are written as escapes (a backslash, "u" and the character's Unicode number) so that every source
// file stays plain ASCII, which copies safely between editors, operating systems and version-control tools.
// In JSX markup the same characters are written as HTML entities instead: &middot; &ndash; &rarr; &hellip;

/** En dash. Stands for "no value" in a table cell, and joins the two ends of a range (2.5 - 4.0). */
export const DASH = '\u2013'
/** Middle dot. Separates short facts on one line. */
export const DOT = '\u00B7'
/** Infinity sign. Days of cover when nothing is being sold. */
export const INFINITY = '\u221E'
/** Minus sign, the same width as a plus sign. */
export const MINUS = '\u2212'
/** Small triangles pointing up and down, for rising and falling numbers. */
export const UP = '\u25B2'
export const DOWN = '\u25BC'

/** Icons. They are ordinary text characters drawn in the system font, so there is no icon file to license or load. */
export const ICON = {
  dashboard: '\u25E7',     // square with the left half filled
  inventory: '\u25A6',     // square with a grid
  signals: '\u25CE',       // bullseye
  forecasts: '\u2197',     // arrow pointing up and to the right
  suppliers: '\u2691',     // flag
  orders: '\u2630',        // three horizontal lines
  settings: '\u2699',      // gear
  pencil: '\u270E',
  arrowRight: '\u2192',
  check: '\u2713',
  cross: '\u00D7',
  refresh: '\u21BB',       // circular arrow
  triangleUp: '\u25B2',
  dot: '\u00B7',
} as const
