"use client";

import { AlertOctagon, AlertTriangle, CheckCircle2, ExternalLink, Info, UploadCloud } from "lucide-react";
import { useRef, useState } from "react";
import { useSession } from "@/lib/session";
import type { Finding, Severity, SeverityCounts } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge } from "./ui/badge";
import { Spinner } from "./ui/misc";

export const SEV_ICON = { critical: AlertOctagon, warning: AlertTriangle, info: Info, verified: CheckCircle2 } as const;

export function SeverityBadge({ s }: { s: Severity }) {
  const { t } = useSession();
  const Icon = SEV_ICON[s];
  return <Badge tone={s}><Icon className="size-3" />{t(`sev_${s}`)}</Badge>;
}

export function SeveritySummary({ counts, compact = false }: { counts?: SeverityCounts; compact?: boolean }) {
  if (!counts || Object.values(counts).every((n) => !n)) return <span className="text-xs text-slate-400">–</span>;
  return (
    <div className="flex flex-wrap gap-1">
      {(["critical", "warning", "info", "verified"] as Severity[]).filter((s) => counts[s]).filter((s) => !compact || s !== "info").map((s) => {
        const Icon = SEV_ICON[s];
        return <Badge key={s} tone={s}><Icon className="size-3" />{counts[s]}</Badge>;
      })}
    </div>
  );
}

const STATUS_TONE: Record<string, "neutral" | "info" | "warning" | "verified" | "navy"> = {
  purchased: "neutral", under_inspection: "warning", preparation: "info", ready_for_sale: "verified", published: "navy", sold: "neutral",
};
export function StatusBadge({ status }: { status: string }) {
  const { t } = useSession();
  return <Badge tone={STATUS_TONE[status] ?? "neutral"}>{t(`st_${status}` as never)}</Badge>;
}

export const STATUSES = ["purchased", "under_inspection", "preparation", "ready_for_sale", "published", "sold"] as const;

export function FindingCard({ f, onResolve }: { f: Finding; onResolve?: (f: Finding) => void }) {
  const { t } = useSession();
  const border = { critical: "border-l-critical", warning: "border-l-warning", info: "border-l-info", verified: "border-l-verified" }[f.severity];
  return (
    <div className={cn("rounded-lg border border-l-4 border-slate-200 bg-white p-4", border, f.resolved_at && "opacity-60")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2"><SeverityBadge s={f.severity} /><h4 className="text-sm font-semibold text-slate-900">{f.title}</h4></div>
        {f.resolved_at ? <Badge tone="verified">{t("resolved")}</Badge> : onResolve && f.severity !== "verified" && (
          <button className="text-xs text-accent hover:underline" onClick={() => onResolve(f)}>{t("resolve")}</button>
        )}
      </div>
      <p className="mt-2 text-sm text-slate-700">{f.description}</p>
      {f.conflicting_values.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2">
          {f.conflicting_values.map((c, i) => (
            <span key={i} className="rounded-md bg-slate-100 px-2 py-1 font-mono text-xs text-slate-800">
              {c.value}{c.date ? ` · ${c.date}` : ""}{c.sources?.length ? <span className="font-sans text-slate-500"> — {c.sources.join(", ")}</span> : null}
            </span>
          ))}
        </div>
      )}
      {(f.source_refs?.length ?? 0) > 0
        ? <p className="mt-2 text-xs text-slate-500">{t("source")}: {Array.from(new Set(f.source_refs!.map((r) => r.page ? `${r.document_name} (${t("page").toLowerCase()} ${r.page})` : r.document_name))).join(", ")}</p>
        : f.source_names.length > 0 && <p className="mt-2 text-xs text-slate-500">{t("source")}: {f.source_names.join(", ")}</p>}
      {f.severity !== "verified" && f.recommended_action && <p className="mt-2 text-sm"><span className="font-medium text-slate-900">{t("recommended_action")}: </span><span className="text-slate-700">{f.recommended_action}</span></p>}
      {f.params.legal_source && (
        <p className="mt-2 text-xs text-slate-500">
          {t("legal_source")}: {f.params.legal_source}
          {f.params.source_url && <a href={f.params.source_url} target="_blank" rel="noopener noreferrer" className="ml-1 inline-flex items-center text-accent"><ExternalLink className="size-3" /></a>}
          {f.params.legal_review_status === "pending_legal_review" && <span className="ml-2 rounded bg-amber-50 px-1.5 py-0.5 text-amber-800">{t("pending_review")}</span>}
        </p>
      )}
      {f.resolution_note && <p className="mt-2 text-xs italic text-slate-500">✓ {f.resolution_note}</p>}
    </div>
  );
}

export function UploadZone({ onFiles, busy, label, accept = ".pdf,.jpg,.jpeg,.png,application/pdf,image/png,image/jpeg" }: { onFiles: (f: File[]) => void; busy?: boolean; label: string; accept?: string }) {
  const ref = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); onFiles(Array.from(e.dataTransfer.files)); }}
      onClick={() => ref.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && ref.current?.click()}
      className={cn("flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-6 py-8 text-center transition-colors", drag ? "border-accent bg-blue-50" : "border-slate-300 bg-white hover:border-slate-400")}
    >
      {busy ? <Spinner className="size-6 text-accent" /> : <UploadCloud className="size-6 text-slate-400" />}
      <p className="text-sm text-slate-600">{label}</p>
      <p className="text-xs text-slate-400">PDF · JPG · PNG</p>
      <input ref={ref} type="file" multiple accept={accept} className="hidden" onChange={(e) => { onFiles(Array.from(e.target.files || [])); e.target.value = ""; }} />
    </div>
  );
}

export function StatCard({ label, value, icon: Icon, tone = "navy", hint }: { label: string; value: React.ReactNode; icon: React.ElementType; tone?: "navy" | "critical" | "warning" | "verified"; hint?: string }) {
  const toneCls = { navy: "bg-navy-900/5 text-navy-900", critical: "bg-red-50 text-critical", warning: "bg-amber-50 text-warning", verified: "bg-emerald-50 text-verified" }[tone];
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <div className={cn("rounded-lg p-1.5", toneCls)}><Icon className="size-4" /></div>
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-navy-900">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}
