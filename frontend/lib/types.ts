export type Severity = "critical" | "warning" | "info" | "verified";
export type SeverityCounts = Partial<Record<Severity, number>>;

export interface Subscription {
  status: string; plan_code: string; plan_name: string; features: string[]; usable: boolean; trial_ends_at: string | null;
  in_payment_grace: boolean; grace_until: string | null; active_vehicles: number; max_active_vehicles: number; over_vehicle_limit_by: number;
}
export interface OrgSummary { id: string; name: string; role: "owner" | "admin" | "employee"; default_language: string; is_pilot: boolean; pilot_ends_at: string | null; subscription: Subscription | null }
export interface Me { id: string; email: string; full_name: string; language: Lang; email_verified: boolean; is_platform_admin: boolean; organisations: OrgSummary[] }
export type Lang = "nl" | "fr" | "en";

export interface Vehicle {
  id: string; reference: string; brand: string | null; model: string | null; version: string | null;
  registration_number: string | null; vin: string | null; first_registration_date: string | null; manufacturing_year: number | null;
  mileage_km: number | null; fuel_type: string | null; transmission: string | null; engine_power_kw: number | null;
  purchase_price: number | null; sale_price: number | null; status: string; description: string | null;
  confirmed_fields: string[]; archived_at: string | null; sold_at: string | null; created_at: string; updated_at: string;
  findings?: SeverityCounts; document_count?: number; processing?: boolean; last_analysis_at?: string | null;
}

export interface VehicleDocument {
  id: string; vehicle_id: string; kind: string; original_filename: string; mime_type: string; size_bytes: number;
  page_count: number | null; doc_type: string | null; doc_type_label: string; doc_type_confidence: number | null;
  doc_type_source: string | null; processing_status: string; processing_error: string | null; text_extraction_method: string | null;
  text_quality: number | null; version: number; supersedes_id: string | null; created_at: string; deleted_at: string | null;
  vehicle?: { id: string; reference: string; label: string }; duplicate_of?: string | null;
}

export interface ExtractedField {
  id: string; document_id: string; document_name: string; field_name: string; field_label: string; value: string;
  normalized_value: string | null; corrected_value: string | null; display_value: string | null; page_number: number | null;
  confidence: number; grounded: boolean; source: "ai" | "rules" | "user"; verification_status: "unverified" | "confirmed" | "corrected" | "rejected";
}

export interface Finding {
  id: string; vehicle_id: string; category: "crosscheck" | "compliance" | "advertisement"; code: string; severity: Severity;
  title: string; description: string; recommended_action: string; source_document_ids: string[]; source_names: string[];
  conflicting_values: { value: string; sources?: string[]; date?: string }[]; origin: string;
  source_refs?: { document_id: string; document_name: string; page: number | null; field: string | null }[];
  params: { rule_code?: string; legal_source?: string; source_url?: string; effective_date?: string; review_date?: string; legal_review_status?: string; outcome?: string };
  resolved_at: string | null; resolution_note: string | null; created_at: string | null;
}

export interface AuditEntry { id: string; action: string; entity_type: string | null; details: Record<string, unknown>; user: string | null; created_at: string; vehicle_id: string | null }
export interface Plan { id: string; code: string; name: string; price_cents: number; currency: string; max_active_vehicles: number; max_members: number; max_ai_analyses_per_month: number; features: string[]; is_active: boolean; stripe_price_id?: string | null; sort_order: number }
