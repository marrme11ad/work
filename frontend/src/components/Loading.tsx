// Loading and error placeholder.

export function Loading({ error }: { error?: string | null }) {
  return <div className={error ? 'empty error' : 'empty'} role={error ? 'alert' : 'status'}>{error ?? 'Loading...'}</div>
}
