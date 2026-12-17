"use client";

import { FileDown, FileText } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { SeveritySummary, StatusBadge } from "@/components/domain";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Alert, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Vehicle } from "@/lib/types";
import { vehicleLabel } from "@/lib/utils";

export default function Reports() {
  const { t, err, has } = useSession();
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<Vehicle[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { const h = setTimeout(() => api.get<{ items: Vehicle[] }>(`/api/vehicles?limit=200${q ? `&q=${encodeURIComponent(q)}` : ""}`).then((r) => setRows(r.items)), 200); return () => clearTimeout(h); }, [q]);
  const dl = (v: Vehicle, l: string) => api.download(`/api/vehicles/${v.id}/report.pdf?lang=${l}`, `${v.reference}-report-${l}.pdf`).catch((e) => setError(err(e)));
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav_reports")} description={t("reports_intro")} />
      {!has("pdf_reports") && <Alert tone="warning">{t("feat_pdf_reports")} – {t("choose_plan")}</Alert>}
      {error && <Alert tone="critical">{error}</Alert>}
      <Card>
        <div className="border-b border-slate-100 p-4"><Input placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" /></div>
        {!rows ? <div className="p-4"><Skeleton className="h-24" /></div> : rows.length === 0 ? <EmptyState icon={FileText} title={t("none")} /> : (
          <Table>
            <THead><tr><TH>{t("vehicle")}</TH><TH>{t("status")}</TH><TH>{t("findings")}</TH><TH className="text-right">{t("download_report")}</TH></tr></THead>
            <TBody>{rows.map((v) => (
              <TR key={v.id}>
                <TD><Link className="font-medium hover:underline" href={`/vehicles/${v.id}`}>{vehicleLabel(v)}</Link><p className="text-xs text-slate-400">{v.reference}</p></TD>
                <TD><StatusBadge status={v.status} /></TD>
                <TD><SeveritySummary counts={v.findings} compact /></TD>
                <TD className="text-right"><div className="flex justify-end gap-1">{["nl", "fr", "en"].map((l) => <Button key={l} size="sm" variant="outline" disabled={!has("pdf_reports")} onClick={() => dl(v, l)}><FileDown />{l.toUpperCase()}</Button>)}</div></TD>
              </TR>
            ))}</TBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
