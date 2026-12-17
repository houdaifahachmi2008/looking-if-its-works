"use client";

import { FileSignature } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Alert, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { formatDate } from "@/lib/utils";

interface Row { id: string; number: string; status: string; language: string; buyer_name: string | null; created_at: string; vehicle: { id: string; reference: string; label: string } }

export default function Contracts() {
  const { t, has } = useSession();
  const [rows, setRows] = useState<Row[] | null>(null);
  useEffect(() => { if (has("contracts")) api.get<Row[]>("/api/contracts").then(setRows); }, [has]);
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav_contracts")} />
      <Alert tone="warning">{t("draft_template_warning")}</Alert>
      {!has("contracts") ? <Alert tone="warning">{t("feat_contracts")} – {t("choose_plan")}</Alert> : (
        <Card>
          {!rows ? <div className="p-4"><Skeleton className="h-24" /></div> : rows.length === 0 ? <EmptyState icon={FileSignature} title={t("none")}><p className="text-xs text-slate-500">{t("tab_contracts")} → {t("vehicle")}</p></EmptyState> : (
            <Table>
              <THead><tr><TH>{t("contract_number")}</TH><TH>{t("vehicle")}</TH><TH>{t("buyer")}</TH><TH>{t("status")}</TH><TH>{t("date")}</TH></tr></THead>
              <TBody>{rows.map((c) => (
                <TR key={c.id}>
                  <TD><Link className="font-medium text-accent hover:underline" href={`/contracts/${c.id}`}>{c.number}</Link> <span className="text-xs text-slate-400">{c.language.toUpperCase()}</span></TD>
                  <TD><Link className="hover:underline" href={`/vehicles/${c.vehicle.id}?tab=contracts`}>{c.vehicle.label || c.vehicle.reference}</Link></TD>
                  <TD>{c.buyer_name ?? "–"}</TD>
                  <TD><Badge tone={c.status === "final" ? "verified" : c.status === "void" ? "critical" : "neutral"}>{c.status}</Badge></TD>
                  <TD className="text-xs text-slate-500">{formatDate(c.created_at, true)}</TD>
                </TR>
              ))}</TBody>
            </Table>
          )}
        </Card>
      )}
    </div>
  );
}
