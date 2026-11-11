// Current theme colours for charts (SVG attributes can't use CSS variables).
import { useEffect, useState } from 'react'

/** Resolved CSS token values for SVG chart attributes (which can't use var()). */
export function useThemeColors() {
  const read = () => {
    const cs = getComputedStyle(document.documentElement)
    const v = (n: string) => cs.getPropertyValue(n).trim()
    return {
      series1: v('--series-1'), series2: v('--series-2'), grid: v('--grid'), axis: v('--axis'),
      muted: v('--muted'), text2: v('--text-2'), surface: v('--surface'),
    }
  }
  const [colors, setColors] = useState(read)
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = () => setColors(read())
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])
  return colors
}
