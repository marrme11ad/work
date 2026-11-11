// Loads JSON from the API, with error state and a reload function.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'

/** Fetch JSON from the API; `reload` re-runs the request. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) return
    let alive = true
    setError(null)
    api.get<T>(path).then(d => alive && setData(d)).catch(e => alive && setError(e.message))
    return () => { alive = false }
  }, [path, tick])
  const reload = useCallback(() => setTick(t => t + 1), [])
  return { data, error, reload }
}
