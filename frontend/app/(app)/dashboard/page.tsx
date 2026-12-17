"use client";

import { AlertOctagon, Car, CheckCircle2, ClipboardList, FileWarning, Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SeveritySummary, StatCard, STATUSES } from "@/components/domain";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { AuditEntry, SeverityCounts } from "@/lib/types";
import { formatDate } from "@/lib/utils";

interface Dash {
  totals: { vehicles: number; active_vehicles: number; under_review: number; ready_for_sale: number; with_critical: number; missing_documents: number; processing: number };
  by_status: Record<string, number>; missing_by_type: Record<string, number>;
  monthly_usage: { month: string; ai_analyses: number; documents: number; reports: number }[];
  recent_analyses: { id: string; vehicle_id: string; reference: string; label: string; counts: SeverityCounts; finished_at: string }[];
  recent_activity: AuditEntry[];
  subscription: { plan_name: string; status: string; usable: boolean; trial_ends_at: string | null; max_active_vehicles: number; active_vehicles: number; ai_analyses_this_month: number; max_ai_analyses_per_month: number } | null;
}

const DOC_LABEL: Record<string, Record<string, string>> = {
  car_pass: { en: "Car-Pass", nl: "Car-Pass", fr: "Car-Pass" },
  registration: { en: "Registration", nl: "Inschrijvingsbewijs", fr: "Immatriculation" },
  inspection: { en: "Inspection", nl: "Keuring", fr: "Contrôle technique" },
};

function Meter({ label, value, max }: { label: string; value: number; max: number }) {
  const pct = Math.min(100, Math.round((value / Math.max(1, max)) * 100));
  return (
    <div>
      <div className="flex justify-between text-xs"><span className="text-slate-600">{label}</span><span className="font-medium text-slate-900">{value} / {max}</span></div>
      <div className="mt-1 h-1.5 rounded-full bg-slate-100"><div className={`h-1.5 rounded-full ${pct > 90 ? "bg-critical" : "bg-accent"}`} style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export default function Dashboard() {
  const { t, lang } = useSession();
  const [d, setD] = useState<Dash | null>(null);
  useEffect(() => { api.get<Dash>("/api/dashboard").then(setD); }, []);
  if (!d) return <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-24" />)}</div>;
  const usage = d.monthly_usage.map((m) => ({ ...m, month: m.month.slice(5) + "/" + m.month.slice(2, 4) }));
  const statusData = STATUSES.map((s) => ({ s: t(`st_${s}` as never), n: d.by_status[s] || 0 }));
  return (
    <div className="space-y-6">
      <PageHeader title={t("nav_dashboard")} actions={d.totals.processing > 0 ? <span className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="size-4 animate-spin" />{d.totals.processing} {t("processing_now")}</span> : undefined} />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label={t("total_vehicles")} value={d.totals.vehicles} icon={Car} />
        <StatCard label={t("under_review")} value={d.totals.under_review} icon={ClipboardList} tone="warning" />
        <StatCard label={t("ready_for_sale_count")} value={d.totals.ready_for_sale} icon={CheckCircle2} tone="verified" />
        <StatCard label={t("with_critical")} value={d.totals.with_critical} icon={AlertOctagon} tone="critical" />
        <StatCard label={t("missing_docs")} value={d.totals.missing_documents} icon={FileWarning} tone="warning" />
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>{t("monthly_usage")}</CardTitle></CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={usage} margin={{ left: -20 }}>
                <CartesianGrid vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: "#f1f5f9" }} contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="documents" name={t("documents")} fill="#0b1b33" radius={[3, 3, 0, 0]} />
                <Bar dataKey="ai_analyses" name={t("nav_inspections")} fill="#2563eb" radius={[3, 3, 0, 0]} />
                <Bar dataKey="reports" name={t("nav_reports")} fill="#93c5fd" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("nav_subscription")}</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {d.subscription ? <>
              <div><p className="text-lg font-semibold text-navy-900">{d.subscription.plan_name}</p>
                <p className="text-xs text-slate-500">{d.subscription.status}{d.subscription.trial_ends_at && ` · ${t("trial_until")} ${formatDate(d.subscription.trial_ends_at)}`}</p></div>
              <Meter label={t("active_vehicles")} value={d.subscription.active_vehicles} max={d.subscription.max_active_vehicles} />
              <Meter label={t("analyses_month")} value={d.subscription.ai_analyses_this_month} max={d.subscription.max_ai_analyses_per_month} />
              <Link href="/subscription" className="text-sm text-accent hover:underline">{t("manage_billing")} →</Link>
            </> : <p className="text-sm text-slate-500">–</p>}
          </CardContent>
        </Card>
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>{t("stock_by_status")}</CardTitle></CardHeader>
          <CardContent className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={statusData} layout="vertical" margin={{ left: 10 }}>
                <XAxis type="number" hide allowDecimals={false} />
                <YAxis type="category" dataKey="s" width={110} tick={{ fontSize: 11, fill: "#475569" }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: "#f1f5f9" }} contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Bar dataKey="n" fill="#12264a" radius={[0, 3, 3, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("recent_analyses")}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {d.recent_analyses.length === 0 && <EmptyState icon={ClipboardList} title={t("none")} />}
            {d.recent_analyses.map((a) => (
              <Link key={a.id} href={`/vehicles/${a.vehicle_id}?tab=findings`} className="flex items-center justify-between gap-2 rounded-lg p-1 hover:bg-slate-50">
                <div className="min-w-0"><p className="truncate text-sm font-medium">{a.label || a.reference}</p><p className="text-xs text-slate-400">{a.reference} · {formatDate(a.finished_at, true)}</p></div>
                <SeveritySummary counts={a.counts} compact />
              </Link>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("missing_by_type")}</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {Object.entries(d.missing_by_type).map(([k, n]) => (
              <div key={k} className="flex items-center justify-between text-sm"><span className="text-slate-600">{DOC_LABEL[k]?.[lang] ?? k}</span><span className={n ? "font-semibold text-warning" : "text-slate-400"}>{n}</span></div>
            ))}
            <div className="border-t border-slate-100 pt-3">
              <p className="mb-2 text-xs font-medium uppercase text-slate-400">{t("recent_activity")}</p>
              {d.recent_activity.slice(0, 5).map((a) => (
                <p key={a.id} className="truncate text-xs text-slate-600"><span className="text-slate-400">{formatDate(a.created_at, true)}</span> · {a.user ?? "system"} · {a.action}</p>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
