// Settings > Locations: where each location is, and supplier countries.
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { DASH, DOT } from '../../utils/symbols'

interface Place {
  label: string; country_code: string | null; region_code: string | null; lat: number | null; lon: number | null
  timezone: string | null; news_terms?: string; source?: 'auto' | 'manual'
}
interface Location { id: number; name: string; type: 'warehouse' | 'online'; city: string; place: Place | null }
interface SupplierRow {
  id: number; name: string; country: string; country_code: string | null; country_name: string | null
  currency: string | null; fx_covered: boolean
}
interface LocationsData {
  locations: Location[]; suppliers: SupplierRow[]; countries: { code: string; name: string }[]; us_states: Record<string, string>
}
interface SearchResult {
  name: string; admin1: string; country: string; country_code: string; population: number | null; place: Place
}

function PlaceEditor({ loc, onSaved, onCancel }: { loc: Location; onSaved: (d: LocationsData) => void; onCancel: () => void }) {
  // Start the search without notes in brackets: "Newark (DC 2)" -> "Newark". [^()] rather than .*? keeps the regex linear-time.
  const [q, setQ] = useState(loc.city.replace(/\([^()]*\)/g, '').trim())
  const [results, setResults] = useState<SearchResult[] | null>(null)
  const [picked, setPicked] = useState<number | null>(null)
  const [terms, setTerms] = useState(loc.place?.news_terms ?? '')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const search = async (e: FormEvent) => {
    e.preventDefault(); setError(null); setBusy(true)
    try {
      const r = await api.get<SearchResult[]>(`/locations/search?q=${encodeURIComponent(q)}`)
      setResults(r); setPicked(r.length ? 0 : null)
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  const save = async () => {
    const place = picked != null && results ? results[picked].place : loc.place
    if (!place) { setError('Search for the place first.'); return }
    setError(null); setBusy(true)
    try { onSaved(await api.put<LocationsData>(`/locations/${loc.id}/place`, { ...place, news_terms: terms })) }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }

  return (
    <div className="place-editor">
      <form className="toolbar" onSubmit={search} style={{ alignItems: 'flex-end' }}>
        <div className="field" style={{ marginBottom: 0, flex: '1 1 240px' }}>
          <label htmlFor={`q-${loc.id}`}>City or town</label>
          <input id={`q-${loc.id}`} value={q} onChange={e => setQ(e.target.value)} placeholder="e.g. Newark, NJ or Rotterdam" />
        </div>
        <button type="submit" className="btn" disabled={busy || q.trim().length < 2}>Search</button>
      </form>
      {results && (results.length
        ? <fieldset className="field">
            <legend>Choose the right place</legend>
            {results.map((r, i) => (
              <label key={i} className="check">
                <input type="radio" name={`pick-${loc.id}`} checked={picked === i} onChange={() => setPicked(i)} />
                <span>{[r.name, r.admin1, r.country].filter(Boolean).join(', ')}
                  {r.population ? <span className="muted"> &middot; population {r.population.toLocaleString()}</span> : null}</span>
              </label>
            ))}
          </fieldset>
        : <p className="muted">No places found. Try the nearest larger town.</p>)}
      <div className="field">
        <label htmlFor={`terms-${loc.id}`}>News keywords (optional)</label>
        <input id={`terms-${loc.id}`} value={terms} onChange={e => setTerms(e.target.value)} maxLength={200}
               placeholder={'e.g. "Port Newark" OR "Newark, N.J."'} />
        <span className="hint">Leave empty to search for the city and state or country. Use quotes for exact phrases and OR between alternatives.</span>
      </div>
      {error && <div className="notice error" role="alert">{error}</div>}
      <div className="toolbar">
        <button className="btn primary" onClick={save} disabled={busy}>Save place</button>
        <button className="btn" onClick={onCancel} type="button">Cancel</button>
      </div>
    </div>
  )
}

export default function LocationsTab() {
  const { data: loaded, error } = useApi<LocationsData>('/locations')
  const [data, setData] = useState<LocationsData | null>(null)
  const [editing, setEditing] = useState<number | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const d = data ?? loaded
  if (!d) return <Loading error={error} />

  const update = async (fn: () => Promise<LocationsData>, done: string) => {
    setErr(null)
    try { setData(await fn()); setMsg(done) } catch (e) { setErr((e as Error).message) }
  }

  return (
    <div className="grid">
      <div className="card table-wrap">
        <h2>Where your locations are</h2>
        <p className="hint" style={{ marginTop: 0 }}>
          Each location's place sets which local news, weather alerts and public holidays the Signals page watches.
          Places are found automatically from the city you imported. Change one here if it picked the wrong place.
          Changes apply from the next check, or straight away with <a href="#/signals">Signals &rarr; Check now</a>.
        </p>
        <table className="top">
          <thead><tr><th>Location</th><th>City in your data</th><th>Watched place</th><th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>
            {d.locations.map(l => (
              <tr key={l.id}>
                <td><b>{l.name}</b><div className="muted small">{l.type === 'online' ? 'Online / fulfilment' : 'Warehouse'}</div></td>
                <td>{l.city || DASH}</td>
                <td>
                  {l.place
                    ? <>{l.place.label}
                        <div className="muted small">
                          {l.place.lat?.toFixed(3)}, {l.place.lon?.toFixed(3)} &middot; {l.place.source === 'manual' ? 'chosen by you' : 'found automatically'}
                          {l.place.news_terms ? ` ${DOT} news: ${l.place.news_terms}` : ''}
                        </div></>
                    : <span className="muted">Not found yet (found on the next check)</span>}
                  {editing === l.id && <PlaceEditor loc={l} onCancel={() => setEditing(null)}
                                                    onSaved={nd => { setData(nd); setEditing(null); setMsg(`Saved the place for ${l.name}.`) }} />}
                </td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {editing !== l.id && <button className="btn small" onClick={() => setEditing(l.id)}>Change</button>}{' '}
                  {l.place?.source === 'manual' && editing !== l.id &&
                    <button className="btn small" onClick={() => update(() => api.del(`/locations/${l.id}/place`), `${l.name} will be found automatically again.`)}>Reset</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card table-wrap">
        <h2>Supplier countries</h2>
        <p className="hint" style={{ marginTop: 0 }}>
          Signals watch each supplier country for strikes, port and shipping problems, disasters, trade policy,
          public holidays and factory closures, plus its currency against your billing currency.
        </p>
        <table>
          <thead><tr><th>Supplier</th><th>Country</th><th>Currency tracking</th></tr></thead>
          <tbody>
            {d.suppliers.map(s => (
              <tr key={s.id}>
                <td>{s.name}</td>
                <td>
                  <label className="sr-only" htmlFor={`cc-${s.id}`}>Country for {s.name}</label>
                  <select id={`cc-${s.id}`} value={s.country_code ?? ''}
                          onChange={e => update(() => api.put(`/suppliers/${s.id}/country`, { country_code: e.target.value }), `Country updated for ${s.name}.`)}>
                    {!s.country_code && <option value="">Not recognised: "{s.country}"</option>}
                    {d.countries.map(c => <option key={c.code} value={c.code}>{c.name}</option>)}
                  </select>
                </td>
                <td>{s.currency ? (s.fx_covered ? s.currency : <span className="muted">{s.currency}: no free daily rates</span>) : DASH}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div role="status" aria-live="polite">{msg && <div className="notice">{msg}</div>}</div>
      {err && <div className="notice error" role="alert">{err}</div>}
    </div>
  )
}
