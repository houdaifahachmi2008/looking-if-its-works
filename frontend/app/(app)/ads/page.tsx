"use client";

import { Copy, Megaphone, Upload } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { FindingCard } from "@/components/domain";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Alert, PageHeader, Spinner } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Finding, Vehicle } from "@/lib/types";

interface AdResult { id: string; vehicle_id: string | null; language: string; version: number; source_text: string; improved_text: string | null; improved_by: string | null; issue_count: number; findings: Finding[] }

function Ads() {
  const { t, err, lang, has } = useSession();
  const search = useSearchParams();
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [vehicleId, setVehicleId] = useState(search.get("vehicle") ?? "");
  const [text, setText] = useState("");
  const [adLang, setAdLang] = useState<string>(lang);
  const [price, setPrice] = useState("");
  const [mileage, setMileage] = useState("");
  const [warranty, setWarranty] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AdResult | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => { api.get<{ items: Vehicle[] }>("/api/vehicles?limit=200").then((r) => setVehicles(r.items)); }, []);
  useEffect(() => { const id = search.get("ad"); if (id) api.get<AdResult>(`/api/advertisements/${id}?lang=${lang}`).then((r) => { setResult(r); setText(r.source_text); setVehicleId(r.vehicle_id ?? ""); }); }, [search, lang]);
  if (!has("ad_checker")) return <><PageHeader title={t("nav_ads")} /><Alert tone="warning">{t("feat_ad_checker")} – {t("choose_plan")}</Alert></>;

  const num = (s: string) => (s.trim() ? Number(s.replace(/[^\d]/g, "")) : null);
  const check = async () => {
    setBusy(true); setError(""); setResult(null);
    try {
      setResult(await api.post<AdResult>("/api/advertisements", { vehicle_id: vehicleId || null, text, language: adLang, improve: true, stated: { price: num(price), mileage_km: num(mileage), warranty_months: num(warranty) } }));
    } catch (e) { setError(err(e)); }
    setBusy(false);
  };
  const extract = async (f: File) => {
    const fd = new FormData(); fd.append("file", f);
    setBusy(true); setError("");
    try { setText((await api.upload<{ text: string }>("/api/advertisements/extract-text", fd)).text); } catch (e) { setError(err(e)); }
    setBusy(false);
  };
  return (
    <div className="space-y-5">
      <PageHeader title={t("nav_ads")} description={t("ads_intro")} />
      <Alert tone="info">{t("no_autopublish")}</Alert>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardContent className="space-y-4 py-6">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t("select_vehicle")}><Select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)}><option value="">{t("no_vehicle")}</option>{vehicles.map((v) => <option key={v.id} value={v.id}>{v.reference} · {[v.brand, v.model].filter(Boolean).join(" ")}</option>)}</Select></Field>
              <Field label={t("ad_language")}><Select value={adLang} onChange={(e) => setAdLang(e.target.value)}>{["nl", "fr", "en"].map((l) => <option key={l} value={l}>{l.toUpperCase()}</option>)}</Select></Field>
            </div>
            <Field label={t("ad_text")}><Textarea rows={12} value={text} onChange={(e) => setText(e.target.value)} /></Field>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label={`${t("sale_price")} (€)`}><Input inputMode="numeric" value={price} onChange={(e) => setPrice(e.target.value)} /></Field>
              <Field label={t("mileage_km")}><Input inputMode="numeric" value={mileage} onChange={(e) => setMileage(e.target.value)} /></Field>
              <Field label="Garantie (m)"><Input inputMode="numeric" value={warranty} onChange={(e) => setWarranty(e.target.value)} /></Field>
            </div>
            {error && <Alert tone="critical">{error}</Alert>}
            <div className="flex flex-wrap justify-between gap-2">
              <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={busy}><Upload />{t("upload_ad")}</Button>
              <input ref={fileRef} type="file" accept=".pdf,.png,.jpg,.jpeg" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) extract(f); e.target.value = ""; }} />
              <Button onClick={check} disabled={busy || text.trim().length < 10}>{busy ? <Spinner className="size-4" /> : <Megaphone />}{t("check_ad")}</Button>
            </div>
          </CardContent>
        </Card>
        <div className="space-y-4">
          {result && <>
            <p className="text-sm text-slate-600">{t("findings")}: <b>{result.issue_count}</b>{result.vehicle_id ? ` · v${result.version}` : ""}</p>
            {result.findings.map((f) => <FindingCard key={f.id} f={f} />)}
            {result.improved_text && (
              <Card>
                <CardHeader className="flex-row items-center justify-between"><div><CardTitle>{t("improved_ad")}</CardTitle><p className="text-xs text-slate-500">{t(result.improved_by === "ai" ? "improved_by_ai" : "improved_by_template")}</p></div>
                  <Button size="sm" variant="outline" onClick={() => { navigator.clipboard.writeText(result.improved_text ?? ""); setCopied(true); setTimeout(() => setCopied(false), 1500); }}><Copy />{copied ? t("copied") : t("copy")}</Button></CardHeader>
                <CardContent><pre className="whitespace-pre-wrap font-sans text-sm text-slate-800">{result.improved_text}</pre></CardContent>
              </Card>
            )}
          </>}
        </div>
      </div>
    </div>
  );
}

export default function Page() { return <Suspense><Ads /></Suspense>; }
