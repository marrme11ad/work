// Settings > Data import: CSV/Excel upload and templates.
import { useState } from 'react'
import { ApiError, api } from '../../api/client'
import { useApp } from '../../state/appContext'

const TEMPLATES = ['locations', 'suppliers', 'products', 'supplier_costs', 'inventory', 'sales', 'purchase_orders']

export default function DataImportTab() {
  const { user, refreshUser } = useApp()
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Record<string, number | string> | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const toB64 = (f: File) => new Promise<string>((res, rej) => {
    const r = new FileReader()
    r.onload = () => res((r.result as string).split(',')[1])
    r.onerror = rej
    r.readAsDataURL(f)
  })
  const run = async () => {
    if (!confirm('Importing replaces all of your organization\'s current planning data (including draft and open POs). Continue?')) return
    setBusy(true); setErr(null); setResult(null)
    try {
      const payload = await Promise.all(files.map(async f => ({ name: f.name, content_base64: await toB64(f) })))
      setResult(await api.post('/import', { files: payload }))
      await refreshUser()
    } catch (e) { setErr(e as ApiError) } finally { setBusy(false) }
  }
  const sample = async () => {
    if (!confirm('Replace your current data with sample data?')) return
    await api.post('/import/sample'); await refreshUser(); setResult({ sample: 'Sample data loaded' })
  }
  return (
    <div className="grid" style={{ maxWidth: 860 }}>
      <div className="card">
        <h2>Import your data</h2>
        <p>
          Currently using <b>{user!.data_source === 'sample' ? 'sample data' : 'your imported data'}</b>. Upload CSV files named after
          the templates below, or one Excel workbook with a sheet for each. Every file is checked first. If anything's wrong, nothing changes and you'll see a list of problems.
        </p>
        <div className="field">
          <label htmlFor="import-files">Files (.csv or .xlsx)</label>
          <input id="import-files" type="file" multiple accept=".csv,.xlsx" onChange={e => setFiles([...(e.target.files ?? [])])} />
        </div>
        {files.length > 0 && <p className="hint">{files.map(f => f.name).join(', ')}</p>}
        <div className="toolbar">
          <button className="btn primary" disabled={!files.length || busy} onClick={run}>{busy ? 'Importing...' : 'Validate and import'}</button>
          <button className="btn" onClick={sample}>Load sample data instead</button>
        </div>
        <div role="status" aria-live="polite">
          {result && <div className="notice">{'sample' in result ? 'Sample data loaded.' :
            `Imported ${result.products} products, ${result.locations} locations, ${result.suppliers} suppliers, ${result.sales_rows} sales rows and ${result.purchase_orders} purchase orders. Data is as of ${result.as_of}.`}</div>}
        </div>
        {err && (
          <div className="notice error" role="alert">
            <b>{err.message}</b>
            {err.errors.length > 0 && <ul>{err.errors.map(e => <li key={e}>{e}</li>)}</ul>}
          </div>
        )}
      </div>
      <div className="card">
        <h2>Templates</h2>
        <p>Required: locations, suppliers, products, supplier_costs, inventory and sales (daily, ideally 6&ndash;12 months). purchase_orders is optional. It powers supplier scores.</p>
        <ul className="inline-list">
          {TEMPLATES.map(t => <li key={t}><a href={`/api/import/templates/${t}.csv`} download>{t}.csv</a></li>)}
        </ul>
      </div>
    </div>
  )
}
