"use client";

import { Archive, ArchiveRestore, ArrowLeft, FileDown, Loader2, Play, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { SeveritySummary, StatusBadge } from "@/components/domain";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Alert, Skeleton } from "@/components/ui/misc";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DataTab, DocumentsTab, FindingsTab, HistoryTab, VehicleAdsTab, VehicleContractsTab } from "@/components/vehicle-tabs";
import { fromDraft, toDraft, VehicleForm, type VehicleDraft } from "@/components/vehicle-form";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Vehicle } from "@/lib/types";
import { formatDate, formatEuro, formatKm, formatPlate, vehicleLabel } from "@/lib/utils";

function Detail() {
  const { id } = useParams<{ id: string }>();
  const search = useSearchParams();
  const router = useRouter();
  const { t, err, has, lang, org } = useSession();
  const [v, setV] = useState<Vehicle | null>(null);
  const [draft, setDraft] = useState<VehicleDraft>({});
  const [tab, setTab] = useState(search.get("tab") || "overview");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [reportLang, setReportLang] = useState<string>(lang);

  const load = useCallback(() => api.get<Vehicle>(`/api/vehicles/${id}`).then((x) => { setV(x); return x; }).catch((e) => setError(err(e))), [id, err]);
  useEffect(() => { load().then((x) => x && setDraft(toDraft(x))); }, [load]);
  useEffect(() => {
    if (!v?.processing) return;
    const h = setInterval(async () => { const x = await load(); if (x && !x.processing) setReloadKey((k) => k + 1); }, 2500);
    return () => clearInterval(h);
  }, [v?.processing, load]);

  if (error && !v) return <Alert tone="critical">{error}</Alert>;
  if (!v) return <div className="space-y-4"><Skeleton className="h-20" /><Skeleton className="h-96" /></div>;

  const run = async (fn: () => Promise<unknown>, ok?: string) => {
    setError(""); setNotice("");
    try { await fn(); if (ok) setNotice(ok); } catch (e) { setError(err(e)); }
  };
  const save = () => run(async () => { const x = await api.patch<Vehicle>(`/api/vehicles/${v.id}`, fromDraft(draft)); setV(x); setDraft(toDraft(x)); }, t("saved"));
  const analyze = () => run(async () => { await api.post(`/api/vehicles/${v.id}/analyze`); await load(); setTab("findings"); });
  const onChanged = () => { load(); };

  return (
    <div className="space-y-5">
      <Link href="/vehicles" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="size-4" />{t("nav_vehicles")}</Link>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold text-navy-900">{vehicleLabel(v) || v.reference}</h1>
            <StatusBadge status={v.status} />
            {v.archived_at && <span className="rounded bg-slate-200 px-2 py-0.5 text-xs">{t("archived")}</span>}
          </div>
          <p className="mt-1 text-sm text-slate-500">{v.reference} · {formatPlate(v.registration_number)} · <span className="font-mono">{v.vin || "VIN –"}</span> · {formatKm(v.mileage_km)} · {formatEuro(v.sale_price)}</p>
          <div className="mt-2 flex items-center gap-3"><SeveritySummary counts={v.findings} />{v.last_analysis_at && <span className="text-xs text-slate-400">{formatDate(v.last_analysis_at, true)}</span>}</div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {v.processing ? <span className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="size-4 animate-spin" />{t("processing")}</span>
            : has("basic_crosscheck") && <Button onClick={analyze}><Play />{t("run_analysis")}</Button>}
          {has("pdf_reports") && <div className="flex items-center gap-1">
            <Select value={reportLang} onChange={(e) => setReportLang(e.target.value)} className="h-9 w-[5.5rem]" aria-label={t("language")}>{["nl", "fr", "en"].map((l) => <option key={l} value={l}>{l.toUpperCase()}</option>)}</Select>
            <Button variant="outline" onClick={() => run(() => api.download(`/api/vehicles/${v.id}/report.pdf?lang=${reportLang}`, `${v.reference}-report-${reportLang}.pdf`))}><FileDown />{t("download_report")}</Button>
          </div>}
          {v.archived_at
            ? <Button variant="ghost" size="icon" title={t("unarchive")} onClick={() => run(async () => { await api.post(`/api/vehicles/${v.id}/unarchive`); await load(); })}><ArchiveRestore /></Button>
            : <Button variant="ghost" size="icon" title={t("archive")} onClick={() => run(async () => { await api.post(`/api/vehicles/${v.id}/archive`); await load(); })}><Archive /></Button>}
          {org?.role !== "employee" && <Button variant="ghost" size="icon" title={t("delete")} onClick={() => confirm(`${t("delete")} ${v.reference}?`) && run(async () => { await api.del(`/api/vehicles/${v.id}`); router.push("/vehicles"); })}><Trash2 className="text-critical" /></Button>}
        </div>
      </div>
      {error && <Alert tone="critical">{error}</Alert>}
      {notice && <Alert tone="success">{notice}</Alert>}
      <Tabs value={tab} onValueChange={(x) => { setTab(x); router.replace(`/vehicles/${v.id}?tab=${x}`, { scroll: false }); }}>
        <TabsList>
          {(["overview", "documents", "data", "findings", "ads", "contracts", "photos", "history"] as const).map((k) => <TabsTrigger key={k} value={k}>{t(`tab_${k}`)}</TabsTrigger>)}
        </TabsList>
        <TabsContent value="overview">
          <Card><CardContent className="space-y-5 py-6">
            {v.confirmed_fields.length > 0 && <p className="text-xs text-slate-500">✓ {v.confirmed_fields.join(", ")}</p>}
            <VehicleForm value={draft} onChange={setDraft} />
            <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setDraft(toDraft(v))}>{t("cancel")}</Button><Button onClick={save}>{t("save")}</Button></div>
          </CardContent></Card>
        </TabsContent>
        <TabsContent value="documents"><DocumentsTab vehicle={v} kind="document" onChanged={onChanged} /></TabsContent>
        <TabsContent value="data"><DataTab key={reloadKey} vehicle={v} onVehicle={(x) => { setV({ ...v, ...x }); setDraft(toDraft({ ...v, ...x })); }} /></TabsContent>
        <TabsContent value="findings"><FindingsTab vehicle={v} reloadKey={reloadKey} /></TabsContent>
        <TabsContent value="ads"><VehicleAdsTab vehicle={v} /></TabsContent>
        <TabsContent value="contracts"><VehicleContractsTab vehicle={v} /></TabsContent>
        <TabsContent value="photos"><DocumentsTab vehicle={v} kind="photo" onChanged={onChanged} /></TabsContent>
        <TabsContent value="history"><HistoryTab key={reloadKey} vehicle={v} /></TabsContent>
      </Tabs>
    </div>
  );
}

export default function Page() {
  return <Suspense><Detail /></Suspense>;
}
