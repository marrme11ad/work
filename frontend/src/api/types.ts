// Shapes of the data the backend API returns.

export type Status = 'stockout' | 'critical' | 'reorder' | 'on_order' | 'overstock' | 'ok'

export interface Rec {
  product_id: number; location_id: number; sku: string; name: string; category: string; location: string
  on_hand: number; on_order: number; avg_daily_demand: number; days_of_cover: number | null
  safety_stock: number; reorder_point: number; order_qty: number; status: Status
  projected_stockout: string | null; supplier_id: number; supplier: string; unit_cost: number
  lead_days: number; order_value: number; inventory_value: number; price: number
  signal_notes: string[]
}

export type Severity = 'low' | 'medium' | 'high'

export type SignalKind = 'news' | 'weather' | 'holiday' | 'fx' | 'fuel'

export interface SuggestedAdjustment {
  kind: 'demand' | 'lead_time'; pct?: number; days?: number; location_id?: number | null; category?: string | null
  product_ids?: number[] | null; supplier_ids?: number[] | null; starts_on: string; ends_on: string; label: string; subject?: string
}

export interface Article { title: string; url: string; domain: string; seen: string }

export interface Signal {
  id: number; kind: SignalKind; topic: string; severity: Severity; scope: 'location' | 'country' | 'market'
  location_id: number | null; location: string | null; place: string; country_code: string | null; title: string
  summary: string
  details: {
    articles?: Article[]; article_count?: number; spike?: { recent: number; normal: number; ratio: number } | null
    link?: string; source?: string; events?: { event: string; headline: string }[]; unit?: string
  } | null
  suggestion: { adjustments: SuggestedAdjustment[]; review: string | null } | null
  ai: { relevant: boolean; summary: string; supply_chain_impact: string; severity: Severity; expected_duration_days: number
        affected_sectors: string[]; model?: string } | null
  status: 'new' | 'applied' | 'dismissed' | 'expired'; starts_on: string; ends_on: string; created_at: string
  updated_at: string; decided_by_name: string | null; decided_at: string | null
}

export interface Adjustment {
  id: number; signal_id: number | null; signal_title: string | null; kind: 'demand' | 'lead_time'; label: string
  starts_on: string; ends_on: string; created_by_name: string | null; created_at: string
}

export interface SignalsOverview {
  signals: Signal[]; adjustments: Adjustment[]; counts: Partial<Record<Signal['status'], number>>
  last_run: { started_at: string; finished_at: string; created: number; updated: number; errors: string[] } | null
  running: boolean; interval_min: number; enabled: boolean
  sources: { id: string; name: string; ok_at: string | null; error_at: string | null; error: string | null }[]
  ai: { enabled: boolean; model: string; calls_today: number; daily_limit: number }
  watching: { kind: 'location' | 'country'; name: string; label: string; suppliers: string[] }[]
}

export interface Supplier {
  id: number; name: string; country: string; contact_email: string; quoted_lead_days: number
  min_order_value: number; orders: number; on_time_rate: number | null; avg_delay_days: number | null
  actual_lead_days: number; fill_rate: number | null; quality_rate: number | null; cost_index: number
  products_supplied: number; overdue_orders: number; score: number; risks: string[]
}

export interface SupplierOption {
  supplier_id: number; supplier: string; unit_cost: number; cost_premium: number; lead_days: number
  supplier_score: number; on_time_rate: number | null; value_score: number; recommended?: boolean
}

export type ModelName = 'holt_winters' | 'linear_regression' | 'average'
export interface ModelErrors { wape: number; mae: number; rmse: number }

export interface Product {
  id: number; sku: string; name: string; category: string; price: number; primary_supplier: string
  on_hand: number; on_order: number; forecast_30d: number; last_30d: number; wape: number; worst_status: Status
  /** The model the forecast uses, and its errors on the 28-day test (units per day) */
  model: ModelName; mae: number; rmse: number
}

export interface Suggestion {
  key: string; supplier_id: number; supplier: string; location_id: number; location: string; total: number
  urgency: number; min_order_value: number; below_minimum: boolean
  lines: { product_id: number; sku: string; name: string; qty: number; unit_cost: number; status: Status; days_of_cover: number | null }[]
}

export interface PO {
  id: number; supplier: string; location: string; status: 'draft' | 'ordered' | 'received' | 'cancelled'
  created_date: string; ordered_date: string | null; expected_date: string | null; received_date: string | null
  note: string | null; value: number; line_count: number
}

export interface ChatReply {
  answer: string
  table: { columns: string[]; rows: (string | number | null)[][] } | null
  suggestions: string[]
  /** 'ai' when the AI model wrote the answer, 'rules' for the built-in answers */
  source?: 'ai' | 'rules'
}

export type Role = 'admin' | 'manager' | 'employee'

export type ReportCategory = 'shortage' | 'damage' | 'delay' | 'price' | 'other'
export type ReportStatus = 'open' | 'applied' | 'resolved' | 'rejected'
/** A message from a member to the admins and managers. */
export interface Report {
  id: number; category: ReportCategory; message: string; status: ReportStatus; reply: string; subject: string
  product_id: number | null; location_id: number | null; po_id: number | null
  proposed_on_hand: number | null; on_hand_before: number | null
  created_by: number | null; author: string; decided_by_name: string | null; decided_at: string | null; created_at: string
}

export interface User {
  id: number; org_id: number; email: string; name: string; role: Role; status: string
  created_at: string; email_alerts: number; org_name: string; data_source: 'sample' | 'imported'; is_demo?: number
  ai_assistant?: number
}

export interface Plan { id: string; name: string; monthly: number; yearly: number; description: string; limits: string[] }

export interface Site {
  product_name: string; public_url: string; legal_reviewed: boolean; prices_are_examples: boolean; min_age: number
  business: Record<'legal_name' | 'address' | 'country' | 'company_number' | 'vat_number' | 'support_email' |
    'privacy_email' | 'phone' | 'eu_representative' | 'uk_representative' | 'governing_law' | 'hosting_provider' |
    'email_provider', string>
  legal_versions: { terms: string; privacy: string; cookies: string; refund: string; dpa: string }
  billing: { currency: string; money_back_days: number; tax_note: string; plans: Plan[] }
  analytics: { enabled: boolean; provider: string; domain: string; events_url: string; privacy_url: string }
  signals_ai: boolean; demo_enabled: boolean; test_account_enabled: boolean
}
