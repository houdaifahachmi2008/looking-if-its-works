"use client";

import { FileText } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { DOC_TYPES } from "@/components/vehicle-tabs";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { VehicleDocument } from "@/lib/types";
import { formatBytes, formatDate } from "@/lib/utils";

export default function Documents() {
  const { t, lang } = useSession();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [data, setData] = useState<{ total: number; items: VehicleDocument[] } | null>(null);
  useEffect(() => {
    const p = new URLSearchParams({ limit: "200", lang });
    if (q) p.set("q", q);
    if (type) p.set("doc_type", type);
    if (status) p.set("status", status);
    const h = setTimeout(() => api.get<typeof data>(`/api/documents?${p}`).then(setData), 200);
    return () => clearTimeout(h);
  }, [q, type, status, lang]);
  return (
    <div>
      <PageHeader title={t("nav_documents")} />
      <Card>
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 md:flex-row">
          <Input placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} className="md:max-w-xs" />
          <Select value={type} onChange={(e) => setType(e.target.value)} className="md:w-56"><option value="">{t("doc_type")}: {t("all")}</option>{DOC_TYPES.map((d) => <option key={d} value={d}>{d.replace(/_/g, " ")}</option>)}</Select>
          <Select value={status} onChange={(e) => setStatus(e.target.value)} className="md:w-48"><option value="">{t("status")}: {t("all")}</option>{["pending", "processing", "done", "failed", "unreadable"].map((s) => <option key={s}>{s}</option>)}</Select>
        </div>
        {!data ? <div className="p-4"><Skeleton className="h-32" /></div> : data.items.length === 0 ? <EmptyState icon={FileText} title={t("none")} /> : (
          <Table>
            <THead><tr><TH>{t("documents")}</TH><TH>{t("doc_type")}</TH><TH>{t("vehicle")}</TH><TH>{t("status")}</TH><TH className="hidden md:table-cell">{t("created")}</TH></tr></THead>
            <TBody>{data.items.map((d) => (
              <TR key={d.id}>
                <TD><p className="max-w-64 truncate font-medium">{d.original_filename}</p><p className="text-xs text-slate-400">{formatBytes(d.size_bytes)} · v{d.version}</p></TD>
                <TD>{d.doc_type_label}</TD>
                <TD><Link className="text-accent hover:underline" href={`/vehicles/${d.vehicle?.id}?tab=documents`}>{d.vehicle?.label || d.vehicle?.reference}</Link><p className="text-xs text-slate-400">{d.vehicle?.reference}</p></TD>
                <TD><Badge tone={d.processing_status === "done" ? "verified" : ["failed", "unreadable"].includes(d.processing_status) ? "critical" : "neutral"}>{d.processing_status}</Badge></TD>
                <TD className="hidden text-xs text-slate-500 md:table-cell">{formatDate(d.created_at, true)}</TD>
              </TR>
            ))}</TBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
