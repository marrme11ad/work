// Loading and error placeholder. While loading, grey shimmering blocks stand in for the page.

export function Loading({ error }: { error?: string | null }) {
  if (error) return <div className="empty error" role="alert">{error}</div>
  return (
    <div className="loading-block" role="status">
      <span className="sr-only">Loading...</span>
      <div className="skeleton" style={{ width: 220, height: 28 }} aria-hidden="true" />
      <div className="grid kpis" aria-hidden="true">
        {[0, 1, 2, 3].map(i => <div key={i} className="skeleton" style={{ height: 96 }} />)}
      </div>
      <div className="skeleton" style={{ height: 280 }} aria-hidden="true" />
    </div>
  )
}
