"use client";

import { STATUSES } from "@/components/domain";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { useSession } from "@/lib/session";
import type { Vehicle } from "@/lib/types";

export type VehicleDraft = Partial<Record<keyof Vehicle, string>>;

export function toDraft(v?: Vehicle): VehicleDraft {
  if (!v) return { status: "purchased" };
  const d: VehicleDraft = {};
  for (const k of FIELDS) { const x = v[k]; d[k] = x == null ? "" : String(x); }
  return d;
}

const FIELDS = ["brand", "model", "version", "registration_number", "vin", "first_registration_date", "manufacturing_year", "mileage_km", "fuel_type", "transmission", "engine_power_kw", "purchase_price", "sale_price", "status", "description"] as const;
const NUM = new Set(["manufacturing_year", "mileage_km", "engine_power_kw", "purchase_price", "sale_price"]);

export function fromDraft(d: VehicleDraft) {
  const out: Record<string, string | number | null> = {};
  for (const k of FIELDS) {
    const raw = (d[k] ?? "").trim();
    if (raw === "" && d[k] === undefined) continue;
    out[k] = raw === "" ? null : NUM.has(k) ? Number(raw.replace(/[^\d.]/g, "")) : raw;
  }
  return out;
}

export function VehicleForm({ value, onChange }: { value: VehicleDraft; onChange: (d: VehicleDraft) => void }) {
  const { t } = useSession();
  const set = (k: keyof Vehicle) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => onChange({ ...value, [k]: e.target.value });
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <Field label={t("brand")}><Input value={value.brand ?? ""} onChange={set("brand")} /></Field>
      <Field label={t("model")}><Input value={value.model ?? ""} onChange={set("model")} /></Field>
      <Field label={t("version")}><Input value={value.version ?? ""} onChange={set("version")} /></Field>
      <Field label={t("vin")}><Input className="font-mono uppercase" maxLength={17} value={value.vin ?? ""} onChange={set("vin")} /></Field>
      <Field label={t("registration_number")}><Input className="font-mono uppercase" value={value.registration_number ?? ""} onChange={set("registration_number")} placeholder="1-ABC-123" /></Field>
      <Field label={t("first_registration_date")}><Input type="date" value={value.first_registration_date ?? ""} onChange={set("first_registration_date")} /></Field>
      <Field label={t("manufacturing_year")}><Input inputMode="numeric" value={value.manufacturing_year ?? ""} onChange={set("manufacturing_year")} /></Field>
      <Field label={t("mileage_km")}><Input inputMode="numeric" value={value.mileage_km ?? ""} onChange={set("mileage_km")} /></Field>
      <Field label={t("fuel_type")}>
        <Select value={value.fuel_type ?? ""} onChange={set("fuel_type")}>
          <option value="">–</option>{["petrol", "diesel", "hybrid", "plugin_hybrid", "electric", "lpg", "cng"].map((f) => <option key={f} value={f}>{f}</option>)}
        </Select>
      </Field>
      <Field label={t("transmission")}>
        <Select value={value.transmission ?? ""} onChange={set("transmission")}><option value="">–</option><option value="manual">manual</option><option value="automatic">automatic</option></Select>
      </Field>
      <Field label={t("engine_power_kw")}><Input inputMode="numeric" value={value.engine_power_kw ?? ""} onChange={set("engine_power_kw")} /></Field>
      <Field label={t("status")}>
        <Select value={value.status ?? "purchased"} onChange={set("status")}>{STATUSES.map((s) => <option key={s} value={s}>{t(`st_${s}` as never)}</option>)}</Select>
      </Field>
      <Field label={t("purchase_price")}><Input inputMode="decimal" value={value.purchase_price ?? ""} onChange={set("purchase_price")} /></Field>
      <Field label={t("sale_price")}><Input inputMode="decimal" value={value.sale_price ?? ""} onChange={set("sale_price")} /></Field>
      <Field label={t("description")} className="sm:col-span-2 lg:col-span-3"><Textarea value={value.description ?? ""} onChange={set("description")} /></Field>
    </div>
  );
}
