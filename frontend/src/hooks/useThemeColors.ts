// Current theme colours for charts (SVG attributes can't use CSS variables).
import { useEffect, useState } from 'react'
import { THEME_CHANGED } from '../lib/theme'

/** Resolved CSS token values for SVG chart attributes (which can't use var()). */
export function useThemeColors() {
  const read = () => {
    const cs = getComputedStyle(document.documentElement)
    const v = (n: string) => cs.getPropertyValue(n).trim()
    return {
      series1: v('--series-1'), series2: v('--series-2'), grid: v('--grid'), axis: v('--axis'),
      muted: v('--muted'), text2: v('--text-2'), surface: v('--surface'), accent3: v('--accent-3'),
    }
  }
  const [colors, setColors] = useState(read)
  useEffect(() => {
    const onChange = () => setColors(read())
    window.addEventListener(THEME_CHANGED, onChange)
    return () => window.removeEventListener(THEME_CHANGED, onChange)
  }, [])
  return colors
}
