"use client";

import { Bot } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { SeveritySummary } from "@/components/domain";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Alert, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { SeverityCounts } from "@/lib/types";
import { formatDate } from "@/lib/utils";

interface Analysis { id: string; kind: string; status: string; engine: string | null; result: { counts?: SeverityCounts; fields?: number; doc_type?: string } | null; error: string | null; created_at: string; finished_at: string | null; vehicle: { id: string; reference: string; label: string } | null; document: { id: string; name: string } | null }

export default function Inspections() {
  const { t } = useSession();
  const [status, setStatus] = useState("");
  const [rows, setRows] = useState<Analysis[] | null>(null);
  useEffect(() => {
    const load = () => api.get<Analysis[]>(`/api/analyses?limit=200${status ? `&status=${status}` : ""}`).then(setRows);
    load();
    const h = setInterval(load, 5000);
    return () => clearInterval(h);
  }, [status]);
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav_inspections")} description={t("inspections_intro")} />
      <Alert tone="info">{t("disclaimer")}</Alert>
      <Card>
        <div className="border-b border-slate-100 p-4"><Select value={status} onChange={(e) => setStatus(e.target.value)} className="w-48"><option value="">{t("status")}: {t("all")}</option>{["queued", "running", "done", "failed"].map((s) => <option key={s}>{s}</option>)}</Select></div>
        {!rows ? <div className="p-4"><Skeleton className="h-32" /></div> : rows.length === 0 ? <EmptyState icon={Bot} title={t("none")} /> : (
          <Table>
            <THead><tr><TH>{t("date")}</TH><TH>Type</TH><TH>{t("vehicle")}</TH><TH>{t("engine")}</TH><TH>{t("status")}</TH><TH>{t("findings")}</TH></tr></THead>
            <TBody>{rows.map((a) => (
              <TR key={a.id}>
                <TD className="text-xs text-slate-500">{formatDate(a.created_at, true)}</TD>
                <TD>{t(a.kind === "cross_check" ? "kind_cross_check" : "kind_document_extraction")}{a.document && <p className="max-w-48 truncate text-xs text-slate-400">{a.document.name}</p>}</TD>
                <TD>{a.vehicle && <Link className="text-accent hover:underline" href={`/vehicles/${a.vehicle.id}?tab=${a.kind === "cross_check" ? "findings" : "data"}`}>{a.vehicle.label || a.vehicle.reference}</Link>}</TD>
                <TD className="font-mono text-xs">{a.engine ?? "–"}</TD>
                <TD><Badge tone={a.status === "done" ? "verified" : a.status === "failed" ? "critical" : "neutral"}>{a.status}</Badge></TD>
                <TD>{a.result?.counts ? <SeveritySummary counts={a.result.counts} compact /> : a.result?.fields != null ? <span className="text-xs text-slate-500">{a.result.fields} {t("field").toLowerCase()}</span> : "–"}</TD>
              </TR>
            ))}</TBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
