// What the import endpoints (backend/app/api/settings.py, /import/...) send.

export interface FieldDef { field: string; label: string; required: boolean; type: string }
export type Catalog = Record<string, { label: string; fields: FieldDef[] }>

export interface Use { kind: string; mapping: Record<string, number | null>; enabled: boolean }
export type DateOrder = 'dmy' | 'mdy'

export interface Analysis {
  key: string; file: string; sheet: string; rows: number; headers: string[]; samples: string[][]
  date_info: Record<string, { order: string; examples: string[] }>
  kind: string; confidence: string; uses: Use[]; skip: boolean; ignored: string[]; remembered: boolean
  date_order: DateOrder | null; notes: string[]; summary: string
}

/** What the person chose for one sheet. */
export interface Decision { skip: boolean; date_order: DateOrder | null; default_location: string | null; uses: Use[] }

export interface Example { key: string; before?: Record<string, unknown>; after: Record<string, unknown> }
export interface FileReport {
  use: number; label: string; kind: string; rows: number; records: number; combined: number
  new: number; changed: number; unchanged: number; skipped: number
  reasons: { reason: string; count: number }[]
  examples_changed: Example[]; examples_new: Example[]
}
export interface Snapshot {
  as_of: string; products: number; locations: number; inventory_value: number
  stockouts: number; reorder_alerts: number; suggested_order_value: number
}
export interface CreatedProduct { sku: string; name: string; referenced: boolean }
export interface Report {
  files: FileReport[]
  created: { locations: string[]; locations_count: number; suppliers: string[]; suppliers_count: number; products: CreatedProduct[]; products_count: number }
  incomplete: { sku: string; name: string; missing: string[] }[]
  incomplete_count: number
  as_of: { before: string | null; after: string | null }
  totals: { new: number; changed: number; unchanged: number; skipped: number }
  impact: { before: Snapshot | null; after: Snapshot | null }
  replaces_sample: boolean
  advice?: Advice
}

export interface AdviceItem { level: 'ok' | 'warn' | 'missing'; title: string; detail: string; fix: string }
export interface Advice { items: AdviceItem[]; summary: string; summary_by: 'ai' | 'rules' }

export interface ImportState {
  status: 'analysing' | 'review' | 'building' | 'report' | 'error'
  progress: number; message: string; created_at: string
  files: { name: string; bytes: number }[]
  analyses: Analysis[]; decisions: Record<string, Partial<Decision>>
  report: Report | null; error: string | null; errors: string[]
}

export interface Summary {
  files: string[]; totals: Report['totals']; created_products: number; incomplete: number; as_of: string | null
  replaced_sample: boolean; matches_demo?: boolean
}
export interface HistoryItem extends Summary { id: number; created_at: string; undone_at: string | null }

export interface ImportResponse {
  state: ImportState | null
  catalog: Catalog
  data_source: 'sample' | 'imported'
  locations: string[]
  undo: { id: number; created_at: string; until: string } | null
  history: HistoryItem[]
  ai: { enabled: boolean; available: boolean }
  summary?: Summary
}
