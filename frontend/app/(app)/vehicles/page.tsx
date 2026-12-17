"use client";

import { Car, Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { SeveritySummary, StatusBadge, STATUSES } from "@/components/domain";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Vehicle } from "@/lib/types";
import { formatEuro, formatKm, formatPlate } from "@/lib/utils";

export default function Vehicles() {
  const { t } = useSession();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [archived, setArchived] = useState(false);
  const [critical, setCritical] = useState(false);
  const [data, setData] = useState<{ total: number; items: Vehicle[] } | null>(null);
  useEffect(() => {
    const p = new URLSearchParams({ limit: "100" });
    if (q) p.set("q", q);
    if (status) p.set("status", status);
    if (archived) p.set("archived", "true");
    if (critical) p.set("has_critical", "true");
    const id = setTimeout(() => api.get<{ total: number; items: Vehicle[] }>(`/api/vehicles?${p}`).then(setData), 200);
    return () => clearTimeout(id);
  }, [q, status, archived, critical]);
  return (
    <div>
      <PageHeader title={t("nav_vehicles")} actions={<Button asChild><Link href="/vehicles/new"><Plus />{t("nav_add_vehicle")}</Link></Button>} />
      <Card>
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 md:flex-row md:items-center">
          <Input placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} className="md:max-w-xs" />
          <Select value={status} onChange={(e) => setStatus(e.target.value)} className="md:w-48">
            <option value="">{t("status")}: {t("all")}</option>
            {STATUSES.map((s) => <option key={s} value={s}>{t(`st_${s}` as never)}</option>)}
          </Select>
          <label className="flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" checked={critical} onChange={(e) => setCritical(e.target.checked)} />{t("only_critical")}</label>
          <label className="flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} />{t("archived")}</label>
        </div>
        {!data ? <div className="space-y-2 p-4">{[1, 2, 3].map((i) => <Skeleton key={i} className="h-10" />)}</div> : data.items.length === 0 ? (
          <EmptyState icon={Car} title={t("none")}><Button asChild variant="outline" size="sm"><Link href="/vehicles/new">{t("nav_add_vehicle")}</Link></Button></EmptyState>
        ) : (
          <Table>
            <THead><tr><TH>{t("vehicle")}</TH><TH>{t("registration_number")}</TH><TH className="hidden md:table-cell">{t("vin")}</TH><TH className="hidden sm:table-cell">{t("mileage_km")}</TH><TH className="hidden lg:table-cell">{t("sale_price")}</TH><TH>{t("status")}</TH><TH>{t("findings")}</TH></tr></THead>
            <TBody>
              {data.items.map((v) => (
                <TR key={v.id} className="cursor-pointer" onClick={() => (window.location.href = `/vehicles/${v.id}`)}>
                  <TD><Link href={`/vehicles/${v.id}`} className="font-medium text-navy-900 hover:underline">{[v.brand, v.model].filter(Boolean).join(" ") || "—"}</Link><p className="text-xs text-slate-400">{v.reference} · {v.document_count ?? 0} {t("documents").toLowerCase()}</p></TD>
                  <TD className="font-mono text-xs">{formatPlate(v.registration_number)}</TD>
                  <TD className="hidden font-mono text-xs md:table-cell">{v.vin || "–"}</TD>
                  <TD className="hidden sm:table-cell">{formatKm(v.mileage_km)}</TD>
                  <TD className="hidden lg:table-cell">{formatEuro(v.sale_price)}</TD>
                  <TD><StatusBadge status={v.status} /></TD>
                  <TD><SeveritySummary counts={v.findings} compact /></TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
