"use client";

import { Check, Eye, FileText, History, Pencil, RefreshCw, Trash2, Upload, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { FindingCard, UploadZone } from "@/components/domain";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Alert, EmptyState, Spinner } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api, ApiError } from "@/lib/api";
import { errorText } from "@/lib/dictionary";
import { useSession } from "@/lib/session";
import type { AuditEntry, ExtractedField, Finding, Vehicle, VehicleDocument } from "@/lib/types";
import { cn, formatBytes, formatDate } from "@/lib/utils";

export const DOC_TYPES = ["car_pass", "registration", "certificate_of_conformity", "inspection", "purchase_invoice", "maintenance", "damage_report", "other"];
const APPLICABLE = new Set(["vin", "registration_number", "brand", "model", "version", "first_registration_date", "manufacturing_year", "mileage_km", "fuel_type", "transmission", "engine_power_kw"]);

/* ---------------- Documents ---------------- */
export function DocumentsTab({ vehicle, kind, onChanged }: { vehicle: Vehicle; kind: "document" | "photo"; onChanged: () => void }) {
  const { t, err, lang, has, org } = useSession();
  const canDeleteDocs = org?.role === "owner" || org?.role === "admin"; // enforced server-side too
  const [docs, setDocs] = useState<VehicleDocument[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<{ tone: "critical" | "warning"; text: string }[]>([]);
  const [preview, setPreview] = useState<{ doc: VehicleDocument; url: string } | null>(null);
  const [versions, setVersions] = useState<VehicleDocument[] | null>(null);
  const replaceTarget = useRef<string | null>(null);
  const replaceInput = useRef<HTMLInputElement>(null);

  const load = useCallback(() => api.get<VehicleDocument[]>(`/api/vehicles/${vehicle.id}/documents?lang=${lang}`).then((d) => setDocs(d.filter((x) => x.kind === kind))), [vehicle.id, lang, kind]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!docs?.some((d) => ["pending", "processing"].includes(d.processing_status))) return;
    const id = setInterval(() => { load(); onChanged(); }, 2500);
    return () => clearInterval(id);
  }, [docs, load, onChanged]);

  const upload = async (files: File[], replaces?: string) => {
    setBusy(true); setMessages([]);
    const msgs: typeof messages = [];
    for (const f of files) {
      const fd = new FormData();
      fd.append("file", f); fd.append("kind", kind);
      if (replaces) fd.append("replaces", replaces);
      try {
        const d = await api.upload<VehicleDocument>(`/api/vehicles/${vehicle.id}/documents`, fd);
        if (d.duplicate_of) msgs.push({ tone: "warning", text: `${f.name}: ${t("duplicate_warning")}` });
      } catch (e) { msgs.push({ tone: "critical", text: `${f.name}: ${err(e)}` }); }
    }
    setMessages(msgs); setBusy(false); load(); onChanged();
  };
  const open = async (d: VehicleDocument) => {
    try { setPreview({ doc: d, url: await api.blobUrl(`/api/documents/${d.id}/file`, d.mime_type) }); } catch (e) { setMessages([{ tone: "critical", text: err(e) }]); }
  };
  const setType = async (d: VehicleDocument, doc_type: string) => {
    try { await api.patch(`/api/documents/${d.id}`, { doc_type }); load(); onChanged(); } catch (e) { setMessages([{ tone: "critical", text: err(e) }]); }
  };
  const act = async (fn: () => Promise<unknown>) => { try { await fn(); load(); onChanged(); } catch (e) { setMessages([{ tone: "critical", text: err(e) }]); } };

  return (
    <div className="space-y-4">
      {!has("document_scanning") ? <Alert tone="warning">{t("sub_inactive")}</Alert> :
        <UploadZone onFiles={(f) => upload(f)} busy={busy} label={kind === "photo" ? t("upload_photos") : t("drop_files")} accept={kind === "photo" ? ".jpg,.jpeg,.png,image/jpeg,image/png" : undefined} />}
      {messages.map((m, i) => <Alert key={i} tone={m.tone}>{m.text}</Alert>)}
      <input ref={replaceInput} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png" onChange={(e) => { const f = e.target.files?.[0]; if (f && replaceTarget.current) upload([f], replaceTarget.current); e.target.value = ""; }} />
      {docs && docs.length === 0 && <EmptyState icon={FileText} title={t("none")} />}
      {kind === "photo" && docs && docs.length > 0 ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">{docs.map((d) => <Photo key={d.id} d={d} onDelete={() => act(() => api.del(`/api/documents/${d.id}`))} />)}</div>
      ) : docs && docs.length > 0 && (
        <Card><Table>
          <THead><tr><TH>{t("documents")}</TH><TH>{t("doc_type")}</TH><TH>{t("status")}</TH><TH className="hidden md:table-cell">{t("created")}</TH><TH className="text-right">{t("actions")}</TH></tr></THead>
          <TBody>{docs.map((d) => (
            <TR key={d.id}>
              <TD><p className="max-w-56 truncate font-medium" title={d.original_filename}>{d.original_filename}</p>
                <p className="text-xs text-slate-400">{formatBytes(d.size_bytes)}{d.page_count ? ` · ${d.page_count} ${t("pages")}` : ""} · v{d.version}{d.text_extraction_method ? ` · ${d.text_extraction_method}` : ""}</p></TD>
              <TD>
                <Select value={d.doc_type ?? ""} onChange={(e) => setType(d, e.target.value)} className="h-8 w-44 text-xs">
                  <option value="" disabled>–</option>
                  {DOC_TYPES.map((x) => <option key={x} value={x}>{x === d.doc_type ? d.doc_type_label : x.replace(/_/g, " ")}</option>)}
                </Select>
                {d.doc_type_source && d.doc_type_source !== "user" && d.doc_type_confidence != null && <p className="mt-0.5 text-[11px] text-slate-400">{t("confidence")} {Math.round(d.doc_type_confidence * 100)}% · {d.doc_type_source}</p>}
              </TD>
              <TD><DocStatus d={d} /></TD>
              <TD className="hidden text-xs text-slate-500 md:table-cell">{formatDate(d.created_at, true)}</TD>
              <TD className="text-right">
                <div className="flex justify-end gap-1">
                  <Button size="icon" variant="ghost" title={t("view")} onClick={() => open(d)}><Eye /></Button>
                  <Button size="icon" variant="ghost" title={t("replace_version")} onClick={() => { replaceTarget.current = d.id; replaceInput.current?.click(); }}><Upload /></Button>
                  {d.version > 1 && <Button size="icon" variant="ghost" title="Versions" onClick={async () => setVersions(await api.get(`/api/documents/${d.id}/versions?lang=${lang}`))}><History /></Button>}
                  {has("ai_extraction") && <Button size="icon" variant="ghost" title={t("reprocess")} onClick={() => act(() => api.post(`/api/documents/${d.id}/reprocess`))}><RefreshCw /></Button>}
                  {canDeleteDocs && <Button size="icon" variant="ghost" title={t("delete")} onClick={() => confirm(`${t("delete")}: ${d.original_filename}?`) && act(() => api.del(`/api/documents/${d.id}`))}><Trash2 /></Button>}
                </div>
              </TD>
            </TR>
          ))}</TBody>
        </Table></Card>
      )}
      <Dialog open={!!preview} onOpenChange={(o) => { if (!o && preview) { URL.revokeObjectURL(preview.url); setPreview(null); } }} title={preview?.doc.original_filename ?? ""} className="max-w-4xl">
        {/* PDFs cannot use sandbox="": Chromium refuses to render a PDF in a sandboxed frame.
            Safety comes from upload validation instead (magic bytes, active content such as
            JavaScript/launch actions rejected) and from the browser's isolated PDF viewer. */}
        {preview && (preview.doc.mime_type === "application/pdf"
          ? <iframe src={preview.url} className="h-[75vh] w-full rounded border" title={preview.doc.original_filename} />
          : <img src={preview.url} alt={preview.doc.original_filename} className="mx-auto max-h-[75vh]" />)}
      </Dialog>
      <Dialog open={!!versions} onOpenChange={(o) => !o && setVersions(null)} title="Versions">
        <ul className="space-y-2 text-sm">{versions?.map((v) => <li key={v.id} className="flex justify-between"><span>v{v.version} · {v.original_filename}</span><span className="text-xs text-slate-500">{formatDate(v.created_at, true)}{v.deleted_at ? " · deleted" : ""}</span></li>)}</ul>
      </Dialog>
    </div>
  );
}

function DocStatus({ d }: { d: VehicleDocument }) {
  const { t } = useSession();
  if (d.processing_status === "done") return <Badge tone="verified">OK{d.text_quality != null && d.text_quality < 0.4 ? " · low quality" : ""}</Badge>;
  if (d.processing_status === "failed" || d.processing_status === "unreadable") return <Badge tone="critical" title={d.processing_error ?? ""}>{d.processing_error || d.processing_status}</Badge>;
  return <span className="flex items-center gap-1.5 text-xs text-slate-500"><Spinner className="size-3" />{t("processing")}</span>;
}

function Photo({ d, onDelete }: { d: VehicleDocument; onDelete: () => void }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => { let u: string; api.blobUrl(`/api/documents/${d.id}/file`).then((x) => { u = x; setUrl(x); }).catch(() => {}); return () => { if (u) URL.revokeObjectURL(u); }; }, [d.id]);
  return (
    <div className="group relative aspect-[4/3] overflow-hidden rounded-lg border bg-slate-100">
      {url ? <img src={url} alt={d.original_filename} className="size-full object-cover" /> : <Spinner className="m-auto mt-10 size-5" />}
      <button onClick={onDelete} className="absolute right-1 top-1 hidden rounded bg-white/90 p-1 text-slate-600 group-hover:block" aria-label="delete"><Trash2 className="size-3.5" /></button>
    </div>
  );
}

/* ---------------- Extracted data review ---------------- */
export function DataTab({ vehicle, onVehicle }: { vehicle: Vehicle; onVehicle: (v: Vehicle) => void }) {
  const { t, err, lang } = useSession();
  const [fields, setFields] = useState<ExtractedField[] | null>(null);
  const [editing, setEditing] = useState<ExtractedField | null>(null);
  const [value, setValue] = useState("");
  const [force, setForce] = useState<ExtractedField | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => api.get<ExtractedField[]>(`/api/vehicles/${vehicle.id}/fields?lang=${lang}`).then(setFields), [vehicle.id, lang]);
  useEffect(() => { load(); }, [load]);

  const review = async (f: ExtractedField, action: string, corrected_value?: string) => {
    setError("");
    try { await api.patch(`/api/fields/${f.id}?lang=${lang}`, { action, corrected_value }); setEditing(null); load(); } catch (e) { setError(err(e)); }
  };
  const apply = async (f: ExtractedField, forced = false) => {
    setError("");
    try { onVehicle(await api.post<Vehicle>(`/api/fields/${f.id}/apply`, { force: forced })); setForce(null); }
    catch (e) { if (e instanceof ApiError && e.detail === "vehicle_value_confirmed_use_force") setForce(f); else setError(err(e)); }
  };
  if (!fields) return <Spinner className="size-5" />;
  if (!fields.length) return <EmptyState icon={FileText} title={t("none")} />;
  const groups = fields.reduce<Record<string, ExtractedField[]>>((acc, f) => { (acc[f.field_name] ??= []).push(f); return acc; }, {});
  return (
    <div className="space-y-4">
      <Alert tone="info">{t("disclaimer")}</Alert>
      {error && <Alert tone="critical">{error}</Alert>}
      <Card><Table>
        <THead><tr><TH>{t("field")}</TH><TH>{t("value")}</TH><TH className="hidden lg:table-cell">{t("source")}</TH><TH>{t("confidence")}</TH><TH>{t("status")}</TH><TH className="text-right">{t("actions")}</TH></tr></THead>
        <TBody>
          {Object.entries(groups).map(([name, list]) => {
            const distinct = new Set(list.filter((f) => f.verification_status !== "rejected").map((f) => f.display_value ?? f.value)).size;
            return list.map((f, i) => (
              <TR key={f.id} className={cn(distinct > 1 && name !== "mileage_record" && "bg-amber-50/40")}>
                <TD className="align-top">{i === 0 && <span className="font-medium">{f.field_label}</span>}{i === 0 && distinct > 1 && name !== "mileage_record" && <Badge tone="warning" className="ml-2">≠</Badge>}</TD>
                <TD className="align-top"><span className="font-mono text-xs">{f.display_value ?? f.value}</span>
                  {f.corrected_value && <p className="text-[11px] text-slate-400 line-through">{f.value}</p>}
                  {!f.grounded && <p className="text-[11px] text-warning">{t("not_in_text")}</p>}
                  {APPLICABLE.has(name) && vehicle.confirmed_fields.includes(name) && <p className="text-[11px] text-slate-400">{t("vehicle")}: {String(vehicle[name as keyof Vehicle] ?? "–")}</p>}
                </TD>
                <TD className="hidden align-top text-xs text-slate-500 lg:table-cell"><span className="block max-w-48 truncate" title={f.document_name}>{f.document_name}</span>{f.page_number ? `${t("page")} ${f.page_number} · ` : ""}{t(f.source === "ai" ? "src_ai" : "src_rules")}</TD>
                <TD className="align-top"><span className={cn("text-xs font-medium", f.confidence < 0.6 ? "text-warning" : "text-slate-700")}>{Math.round(f.confidence * 100)}%</span></TD>
                <TD className="align-top"><Badge tone={({ confirmed: "verified", corrected: "info", rejected: "critical", unverified: "neutral" } as const)[f.verification_status]}>{t(`vs_${f.verification_status}`)}</Badge></TD>
                <TD className="text-right align-top">
                  <div className="flex justify-end gap-1">
                    {f.verification_status === "unverified" ? <>
                      <Button size="icon" variant="ghost" title={t("confirm_value")} onClick={() => review(f, "confirm")}><Check className="text-verified" /></Button>
                      <Button size="icon" variant="ghost" title={t("correct_value")} onClick={() => { setEditing(f); setValue(f.value); }}><Pencil /></Button>
                      <Button size="icon" variant="ghost" title={t("reject_value")} onClick={() => review(f, "reject")}><X className="text-critical" /></Button>
                    </> : <>
                      {APPLICABLE.has(name) && f.verification_status !== "rejected" && <Button size="sm" variant="outline" onClick={() => apply(f)}>{t("apply_to_vehicle")}</Button>}
                      <Button size="icon" variant="ghost" title="Reset" onClick={() => review(f, "reset")}><RefreshCw /></Button>
                    </>}
                  </div>
                </TD>
              </TR>
            ));
          })}
        </TBody>
      </Table></Card>
      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} title={`${t("correct_value")}: ${editing?.field_label ?? ""}`}>
        <div className="space-y-4">
          <Input value={value} onChange={(e) => setValue(e.target.value)} autoFocus />
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setEditing(null)}>{t("cancel")}</Button><Button onClick={() => editing && review(editing, "correct", value)}>{t("save")}</Button></div>
        </div>
      </Dialog>
      <Dialog open={!!force} onOpenChange={(o) => !o && setForce(null)} title={t("force_overwrite")}>
        <p className="text-sm text-slate-700">{errorText("vehicle_value_confirmed_use_force", lang)}</p>
        <p className="mt-2 font-mono text-xs">{String(vehicle[force?.field_name as keyof Vehicle] ?? "")} → {force?.display_value ?? force?.value}</p>
        <div className="mt-4 flex justify-end gap-2"><Button variant="outline" onClick={() => setForce(null)}>{t("cancel")}</Button><Button variant="destructive" onClick={() => force && apply(force, true)}>{t("force_overwrite")}</Button></div>
      </Dialog>
    </div>
  );
}

/* ---------------- Findings ---------------- */
export function FindingsTab({ vehicle, reloadKey }: { vehicle: Vehicle; reloadKey: number }) {
  const { t, err, lang } = useSession();
  const [list, setList] = useState<Finding[] | null>(null);
  const [resolving, setResolving] = useState<Finding | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const load = useCallback(() => api.get<Finding[]>(`/api/vehicles/${vehicle.id}/findings?lang=${lang}`).then(setList), [vehicle.id, lang]);
  useEffect(() => { load(); }, [load, reloadKey]);
  const resolve = async () => {
    if (!resolving) return;
    try { await api.post(`/api/findings/${resolving.id}/resolve`, { note }); setResolving(null); setNote(""); load(); } catch (e) { setError(err(e)); }
  };
  if (!list) return <Spinner className="size-5" />;
  const cats = ["crosscheck", "compliance"] as const;
  return (
    <div className="space-y-6">
      <Alert tone="info">{t("disclaimer")}</Alert>
      {list.length === 0 && <EmptyState icon={FileText} title={t("no_findings_yet")} />}
      {cats.map((c) => {
        const items = list.filter((f) => f.category === c);
        return items.length > 0 && (
          <section key={c} className="space-y-3">
            <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{t(`cat_${c}`)}</h3>
            {items.map((f) => <FindingCard key={f.id} f={f} onResolve={(x) => { setResolving(x); setError(""); }} />)}
          </section>
        );
      })}
      <Dialog open={!!resolving} onOpenChange={(o) => !o && setResolving(null)} title={`${t("resolve")}: ${resolving?.title ?? ""}`}>
        <div className="space-y-3">
          {error && <Alert tone="critical">{error}</Alert>}
          <Field label={t("resolution_note")}><Textarea value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setResolving(null)}>{t("cancel")}</Button><Button disabled={note.trim().length < 3} onClick={resolve}>{t("resolve")}</Button></div>
        </div>
      </Dialog>
    </div>
  );
}

/* ---------------- History ---------------- */
export function HistoryTab({ vehicle }: { vehicle: Vehicle }) {
  const [rows, setRows] = useState<AuditEntry[] | null>(null);
  useEffect(() => { api.get<AuditEntry[]>(`/api/vehicles/${vehicle.id}/timeline`).then(setRows); }, [vehicle.id]);
  if (!rows) return <Spinner className="size-5" />;
  return (
    <Card><CardContent className="py-4">
      <ol className="relative space-y-4 border-l border-slate-200 pl-5">
        {rows.map((r) => (
          <li key={r.id} className="relative">
            <span className="absolute -left-[25px] top-1.5 size-2.5 rounded-full bg-accent" />
            <p className="text-sm font-medium text-slate-900">{r.action}</p>
            <p className="text-xs text-slate-500">{formatDate(r.created_at, true)} · {r.user ?? "system"}</p>
            {Object.keys(r.details || {}).length > 0 && <p className="mt-1 break-all font-mono text-[11px] text-slate-500">{Object.entries(r.details).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ")}</p>}
          </li>
        ))}
      </ol>
    </CardContent></Card>
  );
}

/* ---------------- Ads & contracts lists for a vehicle ---------------- */
export function VehicleAdsTab({ vehicle }: { vehicle: Vehicle }) {
  const { t, has, err } = useSession();
  const [ads, setAds] = useState<{ id: string; version: number; issue_count: number; created_at: string; language: string }[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { if (has("ad_checker")) api.get<typeof ads>(`/api/advertisements?vehicle_id=${vehicle.id}`).then(setAds).catch((e) => setError(err(e))); }, [vehicle.id, has, err]);
  if (!has("ad_checker")) return <Alert tone="warning">{t("feat_ad_checker")} – feature_not_in_plan</Alert>;
  return (
    <div className="space-y-3">
      {error && <Alert tone="critical">{error}</Alert>}
      <Button asChild><Link href={`/ads?vehicle=${vehicle.id}`}>{t("check_ad")}</Link></Button>
      {ads?.length === 0 && <EmptyState icon={FileText} title={t("none")} />}
      {ads && ads.length > 0 && <Card><Table><THead><tr><TH>Version</TH><TH>{t("ad_language")}</TH><TH>{t("findings")}</TH><TH>{t("date")}</TH></tr></THead>
        <TBody>{ads.map((a) => <TR key={a.id}><TD><Link className="text-accent hover:underline" href={`/ads?ad=${a.id}`}>v{a.version}</Link></TD><TD>{a.language.toUpperCase()}</TD><TD>{a.issue_count}</TD><TD>{formatDate(a.created_at, true)}</TD></TR>)}</TBody></Table></Card>}
    </div>
  );
}

export function VehicleContractsTab({ vehicle }: { vehicle: Vehicle }) {
  const { t, has, err, lang } = useSession();
  const [list, setList] = useState<{ id: string; number: string; status: string; language: string; created_at: string }[] | null>(null);
  const [templates, setTemplates] = useState<{ id: string; name: string; language: string }[]>([]);
  const [tpl, setTpl] = useState("");
  const [buyerType, setBuyerType] = useState("consumer");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!has("contracts")) return;
    api.get<typeof list>(`/api/contracts?vehicle_id=${vehicle.id}`).then(setList);
    api.get<typeof templates>("/api/contract-templates").then((ts) => { setTemplates(ts); setTpl(ts.find((x) => x.language === lang)?.id ?? ts[0]?.id ?? ""); });
  }, [vehicle.id, has, lang]);
  if (!has("contracts")) return <Alert tone="warning">{t("feat_contracts")} – feature_not_in_plan</Alert>;
  const create = async () => {
    try { const c = await api.post<{ id: string }>(`/api/vehicles/${vehicle.id}/contracts`, { template_id: tpl, buyer_type: buyerType }); window.location.href = `/contracts/${c.id}`; }
    catch (e) { setError(err(e)); }
  };
  return (
    <div className="space-y-4">
      <Alert tone="warning">{t("draft_template_warning")}</Alert>
      {error && <Alert tone="critical">{error}</Alert>}
      <Card><CardHeader><CardTitle>{t("new_contract")}</CardTitle></CardHeader><CardContent className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Field label={t("template")}><Select value={tpl} onChange={(e) => setTpl(e.target.value)}>{templates.map((x) => <option key={x.id} value={x.id}>{x.name} ({x.language.toUpperCase()})</option>)}</Select></Field>
        <Field label={t("buyer_type")}><Select value={buyerType} onChange={(e) => setBuyerType(e.target.value)}><option value="consumer">{t("consumer")}</option><option value="business">{t("business")}</option></Select></Field>
        <Button onClick={create} disabled={!tpl}>{t("new_contract")}</Button>
      </CardContent></Card>
      {list && list.length > 0 && <Card><Table><THead><tr><TH>{t("contract_number")}</TH><TH>{t("status")}</TH><TH>{t("date")}</TH></tr></THead>
        <TBody>{list.map((c) => <TR key={c.id}><TD><Link className="text-accent hover:underline" href={`/contracts/${c.id}`}>{c.number}</Link></TD><TD><Badge tone={c.status === "final" ? "verified" : "neutral"}>{c.status}</Badge></TD><TD>{formatDate(c.created_at, true)}</TD></TR>)}</TBody></Table></Card>}
    </div>
  );
}
