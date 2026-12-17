"use client";

import { ArrowLeft, FileDown, Lock } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { SeverityBadge } from "@/components/domain";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Alert, PageHeader, Skeleton } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Severity } from "@/lib/types";

interface Contract {
  id: string; vehicle_id: string; number: string; language: string; status: string; version: number; data: Record<string, string | number | null>;
  template: { name: string; legal_review_status: string; version: number } | null; preview: string | null;
  issues: { severity: Severity; title: string; description: string; recommended_action: string; rule_code: string; legal_source: string; legal_review_status: string }[];
}

const GROUPS: { title: string; keys: string[]; long?: string[] }[] = [
  { title: "buyer", keys: ["buyer_type", "buyer_name", "buyer_address", "buyer_email", "buyer_phone"] },
  { title: "seller", keys: ["seller_name", "seller_address", "seller_enterprise_number", "seller_vat_number"] },
  { title: "vehicle", keys: ["brand", "model", "version", "vin", "registration_number", "first_registration_date", "mileage_km", "fuel_type", "transmission"] },
  { title: "sale", keys: ["contract_number", "contract_date", "price", "deposit", "payment_method", "delivery_date", "delivery_place", "documents_handed_over", "warranty_months", "warranty_terms", "special_conditions"], long: ["warranty_terms", "special_conditions", "documents_handed_over"] },
];

export default function ContractEditor() {
  const { id } = useParams<{ id: string }>();
  const { t, err } = useSession();
  const [c, setC] = useState<Contract | null>(null);
  const [data, setData] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const set = (x: Contract) => { setC(x); setData(Object.fromEntries(Object.entries(x.data).map(([k, v]) => [k, v == null ? "" : String(v)]))); };
  useEffect(() => { api.get<Contract>(`/api/contracts/${id}`).then(set).catch((e) => setError(err(e))); }, [id, err]);
  if (!c) return error ? <Alert tone="critical">{error}</Alert> : <Skeleton className="h-96" />;
  const locked = c.status !== "draft";
  const save = async (status?: string) => {
    setError(""); setNotice("");
    try {
      const changed = Object.fromEntries(Object.entries(data).filter(([k, v]) => String(c.data[k] ?? "") !== v).map(([k, v]) => [k, v === "" ? null : v]));
      set(await api.patch<Contract>(`/api/contracts/${c.id}`, { data: locked || !Object.keys(changed).length ? undefined : changed, status }));
      setNotice(t("saved"));
    } catch (e) { setError(err(e)); }
  };
  const label = (k: string) => k.replace(/_/g, " ");
  return (
    <div className="space-y-5">
      <Link href="/contracts" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="size-4" />{t("nav_contracts")}</Link>
      <PageHeader title={`${c.number}`} description={`${c.template?.name ?? ""} · v${c.version}`} actions={<>
        <Badge tone={c.status === "final" ? "verified" : "neutral"}>{c.status}</Badge>
        <Button variant="outline" onClick={() => api.download(`/api/contracts/${c.id}/pdf`, `${c.number}.pdf`).catch((e) => setError(err(e)))}><FileDown />PDF</Button>
        {!locked && <Button variant="outline" onClick={() => save()}>{t("save")}</Button>}
        {!locked && <Button onClick={() => confirm(t("finalize") + "?") && save("final")}><Lock />{t("finalize")}</Button>}
      </>} />
      <Alert tone="warning">{t("draft_template_warning")}</Alert>
      {error && <Alert tone="critical">{error}</Alert>}
      {notice && <Alert tone="success">{notice}</Alert>}
      <div className="grid gap-6 xl:grid-cols-5">
        <div className="space-y-4 xl:col-span-3">
          {GROUPS.map((g) => (
            <Card key={g.title}><CardHeader><CardTitle className="capitalize">{g.title === "buyer" ? t("buyer") : g.title === "vehicle" ? t("vehicle") : g.title}</CardTitle></CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-2">
                {g.keys.map((k) => g.long?.includes(k) ? (
                  <Field key={k} label={label(k)} className="sm:col-span-2"><Textarea disabled={locked} value={data[k] ?? ""} onChange={(e) => setData({ ...data, [k]: e.target.value })} /></Field>
                ) : k === "buyer_type" ? (
                  <Field key={k} label={t("buyer_type")}><Select disabled={locked} value={data[k] ?? "consumer"} onChange={(e) => setData({ ...data, [k]: e.target.value })}><option value="consumer">{t("consumer")}</option><option value="business">{t("business")}</option></Select></Field>
                ) : (
                  <Field key={k} label={label(k)}><Input disabled={locked} value={data[k] ?? ""} onChange={(e) => setData({ ...data, [k]: e.target.value })} /></Field>
                ))}
              </CardContent>
            </Card>
          ))}
        </div>
        <div className="space-y-4 xl:col-span-2">
          <Card><CardHeader><CardTitle>{t("contract_checks")}</CardTitle></CardHeader><CardContent className="space-y-3">
            {c.issues.map((i, n) => (
              <div key={n} className="rounded-lg border border-slate-200 p-3">
                <div className="flex items-center gap-2"><SeverityBadge s={i.severity} /><span className="text-sm font-medium">{i.title}</span></div>
                <p className="mt-1 text-xs text-slate-600">{i.description}</p>
                <p className="mt-1 text-[11px] text-slate-400">{i.rule_code} · {i.legal_source}{i.legal_review_status === "pending_legal_review" ? ` · ${t("pending_review")}` : ""}</p>
              </div>
            ))}
          </CardContent></Card>
          <Card><CardHeader><CardTitle>{t("preview")}</CardTitle></CardHeader><CardContent><pre className="max-h-[70vh] overflow-auto whitespace-pre-wrap font-serif text-[13px] leading-relaxed text-slate-800">{c.preview}</pre></CardContent></Card>
        </div>
      </div>
    </div>
  );
}
