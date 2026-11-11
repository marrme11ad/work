// A number that counts up to its value when it first appears. Screen readers get the final value only.
import { useEffect, useState } from 'react'

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export function CountUp({ value, format = n => Math.round(n).toLocaleString(), duration = 800 }:
  { value: number; format?: (n: number) => string; duration?: number }) {
  const [shown, setShown] = useState(() => (reducedMotion() ? value : 0))
  useEffect(() => {
    if (reducedMotion()) { setShown(value); return }
    let frame = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration)
      setShown(value * (1 - Math.pow(1 - t, 3))) // ease-out
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    // Browsers pause animation frames in background tabs: make sure the real value shows regardless.
    const done = setTimeout(() => { cancelAnimationFrame(frame); setShown(value) }, duration + 150)
    return () => { cancelAnimationFrame(frame); clearTimeout(done) }
  }, [value, duration])
  const final = format(value)
  return <><span aria-hidden="true">{shown === value ? final : format(shown)}</span><span className="sr-only">{final}</span></>
}
