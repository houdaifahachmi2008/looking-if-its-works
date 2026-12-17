"use client";

import { ShieldAlert } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { StatCard } from "@/components/domain";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Alert, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Plan } from "@/lib/types";
import { formatDate } from "@/lib/utils";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Any = Record<string, any>;
const ALL_FEATURES = ["document_scanning", "ai_extraction", "basic_crosscheck", "advanced_crosscheck", "ad_checker", "compliance_checklist", "pdf_reports", "contracts", "multiple_employees", "advanced_reporting", "priority_processing"];
const SUB_STATUSES = ["trialing", "active", "past_due", "canceled", "unpaid", "incomplete"];

function useMsg() {
  const { err } = useSession();
  const [m, setM] = useState<{ tone: "critical" | "success"; text: string } | null>(null);
  const run = async (fn: () => Promise<unknown>) => { setM(null); try { await fn(); setM({ tone: "success", text: "OK" }); return true; } catch (e) { setM({ tone: "critical", text: err(e) }); return false; } };
  return { run, view: m && <Alert tone={m.tone}>{m.text}</Alert> };
}

function Overview() {
  const [o, setO] = useState<Any | null>(null);
  const [ai, setAi] = useState<Any | null>(null);
  const [usage, setUsage] = useState<Any | null>(null);
  useEffect(() => { api.get<Any>("/api/admin/overview").then(setO); api.get<Any>("/api/admin/ai").then(setAi); api.get<Any>("/api/admin/usage").then(setUsage); }, []);
  if (!o) return <Skeleton className="h-40" />;
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <StatCard label="Organisations" value={o.organisations} icon={ShieldAlert} />
        <StatCard label="Users" value={o.users} icon={ShieldAlert} />
        <StatCard label="Vehicles" value={o.vehicles} icon={ShieldAlert} />
        <StatCard label="Documents" value={o.documents} icon={ShieldAlert} />
        <StatCard label="MRR (active, list price)" value={`€${(o.mrr_cents / 100).toFixed(0)}`} icon={ShieldAlert} tone="verified" />
        <StatCard label="Errors (30d)" value={o.errors_last_30d} icon={ShieldAlert} tone={o.errors_last_30d ? "critical" : "navy"} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card><CardHeader><CardTitle>Subscriptions</CardTitle></CardHeader><CardContent className="space-y-1 text-sm">{Object.entries(o.subscriptions_by_status).map(([k, v]) => <p key={k} className="flex justify-between"><span>{k}</span><b>{String(v)}</b></p>)}</CardContent></Card>
        <Card><CardHeader><CardTitle>Usage (30d)</CardTitle></CardHeader><CardContent className="space-y-1 text-sm">{usage && Object.entries(usage.by_metric).map(([k, v]) => <p key={k} className="flex justify-between"><span>{k}</span><b>{String(v)}</b></p>)}</CardContent></Card>
        <Card><CardHeader><CardTitle>AI processing (30d) · queue {ai?.queue ?? "–"}</CardTitle></CardHeader><CardContent className="space-y-1 text-xs">
          {ai?.breakdown.map((b: Any, i: number) => <p key={i} className="flex justify-between gap-2"><span>{b.kind} · {b.engine ?? "–"} · {b.status}</span><span>{b.count}× · {b.input_tokens + b.output_tokens} tok · {b.avg_seconds ?? "–"}s</span></p>)}
          {(ai?.recent_failures?.length ?? 0) > 0 && <p className="pt-2 font-medium text-critical">Recent failures: {ai?.recent_failures.length}</p>}
        </CardContent></Card>
      </div>
    </div>
  );
}

function Orgs({ plans }: { plans: Plan[] }) {
  const [rows, setRows] = useState<Any[]>([]);
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<Any | null>(null);
  const [pilot, setPilot] = useState<Any | null>(null);
  const m = useMsg();
  const load = useCallback(() => api.get<Any[]>(`/api/admin/organisations${q ? `?q=${encodeURIComponent(q)}` : ""}`).then(setRows), [q]);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="space-y-3">
      {m.view}
      <Input placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" />
      <Card><Table>
        <THead><tr><TH>Organisation</TH><TH>Members</TH><TH>Vehicles</TH><TH>Docs</TH><TH>Plan</TH><TH>Status</TH><TH /></tr></THead>
        <TBody>{rows.map((o) => (
          <TR key={o.id}><TD><p className="font-medium">{o.name} {o.is_pilot && <Badge tone="info">pilot{o.pilot_label ? ` · ${o.pilot_label}` : ""}</Badge>}</p><p className="text-xs text-slate-400">{o.enterprise_number ?? ""} {o.city ?? ""} · {formatDate(o.created_at)}</p></TD>
            <TD>{o.members}</TD><TD>{o.vehicles}</TD><TD>{o.documents}</TD><TD>{o.subscription?.plan_code ?? "–"}</TD>
            <TD><Badge tone={o.subscription?.status === "active" ? "verified" : o.subscription?.status === "trialing" ? "info" : "warning"}>{o.subscription?.status ?? "none"}</Badge></TD>
            <TD className="space-x-1 whitespace-nowrap">{o.subscription && <Button size="sm" variant="outline" onClick={() => setEdit({ ...o.subscription, org: o.name })}>Edit</Button>}
              <Button size="sm" variant="ghost" onClick={() => setPilot({ id: o.id, org: o.name, is_pilot: !o.is_pilot, pilot_label: o.pilot_label ?? o.name, pilot_ends_at: o.pilot_ends_at })}>{o.is_pilot ? "End pilot" : "Make pilot"}</Button></TD></TR>
        ))}</TBody>
      </Table></Card>
      <Dialog open={!!edit} onOpenChange={(x) => !x && setEdit(null)} title={`Subscription · ${edit?.org ?? ""}`}>
        {edit && <div className="space-y-3">
          <Field label="Plan"><Select value={edit.plan_code} onChange={(e) => setEdit({ ...edit, plan_code: e.target.value })}>{plans.map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}</Select></Field>
          <Field label="Status"><Select value={edit.status} onChange={(e) => setEdit({ ...edit, status: e.target.value })}>{SUB_STATUSES.map((s) => <option key={s}>{s}</option>)}</Select></Field>
          <Field label="Trial ends"><Input type="date" value={edit.trial_ends_at?.slice(0, 10) ?? ""} onChange={(e) => setEdit({ ...edit, trial_ends_at: e.target.value })} /></Field>
          <p className="text-xs text-slate-500">Manual changes do not change anything in Stripe; Stripe webhooks may overwrite them.</p>
          <Button onClick={async () => { if (await m.run(() => api.patch(`/api/admin/subscriptions/${edit.id}`, { plan_code: edit.plan_code, status: edit.status, trial_ends_at: edit.trial_ends_at ? new Date(edit.trial_ends_at).toISOString() : null }))) { setEdit(null); load(); } }}>Save</Button>
        </div>}
      </Dialog>
      <Dialog open={!!pilot} onOpenChange={(x) => !x && setPilot(null)} title={`${pilot?.is_pilot ? "Make pilot" : "End pilot"} · ${pilot?.org ?? ""}`}>
        {pilot && <div className="space-y-3">
          {pilot.is_pilot ? <>
            <Field label="Pilot label (dealership)"><Input value={pilot.pilot_label ?? ""} onChange={(e) => setPilot({ ...pilot, pilot_label: e.target.value })} /></Field>
            <Field label="Pilot ends"><Input type="date" value={pilot.pilot_ends_at?.slice(0, 10) ?? ""} onChange={(e) => setPilot({ ...pilot, pilot_ends_at: e.target.value })} /></Field>
            <p className="text-xs text-slate-500">Pilot plan (not billed), read-only after the end date.</p>
          </> : <p className="text-sm text-slate-600">The organisation returns to a normal Professional trial and can subscribe. Data is kept.</p>}
          <Button onClick={async () => { if (await m.run(() => api.patch(`/api/admin/organisations/${pilot.id}/pilot`, { is_pilot: pilot.is_pilot, pilot_label: pilot.pilot_label || null, pilot_ends_at: pilot.pilot_ends_at ? new Date(pilot.pilot_ends_at).toISOString() : null }))) { setPilot(null); load(); } }}>Save</Button>
        </div>}
      </Dialog>
    </div>
  );
}

function Pilot() {
  const [rows, setRows] = useState<Any[] | null>(null);
  const [health, setHealth] = useState<Any | null>(null);
  useEffect(() => { api.get<Any[]>("/api/admin/pilot").then(setRows); api.get<Any>("/api/admin/health").then(setHealth); }, []);
  const use = (a: number | null, b: number | null) => <span className={b && a != null && a >= b * 0.8 ? "font-semibold text-critical" : ""}>{a ?? "–"} / {b ?? "–"}</span>;
  return (
    <div className="space-y-4">
      {health && <Card><CardHeader><CardTitle>Platform health</CardTitle></CardHeader><CardContent className="grid gap-1 text-xs sm:grid-cols-3">
        {Object.entries(health).map(([k, v]) => <p key={k} className="flex justify-between gap-2"><span className="text-slate-500">{k}</span><b className="truncate">{typeof v === "object" && v !== null ? JSON.stringify(v) : String(v)}</b></p>)}
      </CardContent></Card>}
      {!rows ? <Skeleton className="h-40" /> : rows.length === 0 ? <Alert tone="info">No pilot accounts yet. Use &quot;Make pilot&quot; on the Organisations tab or give a dealership a PILOT_SIGNUP_CODES code.</Alert> : <Card><Table>
        <THead><tr><TH>Pilot</TH><TH>Ends</TH><TH>Members</TH><TH>Active vehicles</TH><TH>AI this month</TH><TH>Docs (7d / total)</TH><TH>Failed jobs 7d</TH><TH>Errors 7d</TH><TH>Last activity</TH></tr></THead>
        <TBody>{rows.map((r) => (
          <TR key={r.id}><TD><p className="font-medium">{r.name}</p><p className="text-xs text-slate-400">{r.pilot_label} · {r.subscription_status}</p></TD>
            <TD className="text-xs">{formatDate(r.pilot_ends_at)}{r.days_left != null && <span className="text-slate-400"> ({r.days_left}d)</span>}</TD>
            <TD>{use(r.members, r.max_members)}</TD><TD>{use(r.active_vehicles, r.max_active_vehicles)}</TD><TD>{use(r.ai_calls_this_month, r.max_ai_per_month)}</TD>
            <TD>{r.documents_last_7d} / {r.documents_total}</TD><TD>{r.failed_jobs_last_7d}</TD><TD>{r.errors_last_7d}</TD><TD className="text-xs">{formatDate(r.last_activity_at, true)}</TD></TR>
        ))}</TBody>
      </Table></Card>}
    </div>
  );
}

function Users() {
  const [rows, setRows] = useState<Any[]>([]);
  const [q, setQ] = useState("");
  const m = useMsg();
  const load = useCallback(() => api.get<Any[]>(`/api/admin/users${q ? `?q=${encodeURIComponent(q)}` : ""}`).then(setRows), [q]);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="space-y-3">
      {m.view}
      <Input placeholder="Search email…" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" />
      <Card><Table>
        <THead><tr><TH>User</TH><TH>Verified</TH><TH>Orgs</TH><TH>Last login</TH><TH>Status</TH><TH /></tr></THead>
        <TBody>{rows.map((u) => (
          <TR key={u.id}><TD><p className="font-medium">{u.full_name}</p><p className="text-xs text-slate-400">{u.email}{u.is_platform_admin ? " · platform admin" : ""}</p></TD>
            <TD>{u.email_verified ? "✓" : "–"}</TD><TD>{u.organisations}</TD><TD className="text-xs">{formatDate(u.last_login_at, true)}</TD>
            <TD><Badge tone={u.is_active ? "verified" : "critical"}>{u.is_active ? "active" : "disabled"}</Badge></TD>
            <TD>{!u.is_platform_admin && <Button size="sm" variant="outline" onClick={async () => { await m.run(() => api.patch(`/api/admin/users/${u.id}`, { is_active: !u.is_active })); load(); }}>{u.is_active ? "Disable" : "Enable"}</Button>}</TD></TR>
        ))}</TBody>
      </Table></Card>
    </div>
  );
}

function Plans({ plans, reload }: { plans: Plan[]; reload: () => void }) {
  const [edit, setEdit] = useState<Any | null>(null);
  const m = useMsg();
  const blank = { code: "", name: "", price_cents: 0, currency: "EUR", stripe_price_id: "", max_active_vehicles: 10, max_members: 1, max_ai_analyses_per_month: 100, features: [], is_active: true, sort_order: 10 };
  return (
    <div className="space-y-3">
      {m.view}
      <Button onClick={() => setEdit(blank)}>New plan</Button>
      <Card><Table>
        <THead><tr><TH>Plan</TH><TH>Price</TH><TH>Vehicles</TH><TH>Members</TH><TH>AI / month</TH><TH>Stripe price</TH><TH /></tr></THead>
        <TBody>{plans.map((p) => (
          <TR key={p.id}><TD><p className="font-medium">{p.name}</p><p className="text-xs text-slate-400">{p.code}{!p.is_active ? " · inactive" : ""}</p></TD><TD>€{(p.price_cents / 100).toFixed(2)}</TD><TD>{p.max_active_vehicles}</TD><TD>{p.max_members}</TD><TD>{p.max_ai_analyses_per_month}</TD>
            <TD className="font-mono text-xs">{p.stripe_price_id || <span className="text-warning">not set</span>}</TD><TD><Button size="sm" variant="outline" onClick={() => setEdit({ ...p, stripe_price_id: p.stripe_price_id ?? "" })}>Edit</Button></TD></TR>
        ))}</TBody>
      </Table></Card>
      <Dialog open={!!edit} onOpenChange={(x) => !x && setEdit(null)} title={edit?.id ? `Edit ${edit.name}` : "New plan"} className="max-w-2xl">
        {edit && <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            {(["code", "name", "stripe_price_id"] as const).map((k) => <Field key={k} label={k}><Input value={edit[k] ?? ""} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} /></Field>)}
            {(["price_cents", "max_active_vehicles", "max_members", "max_ai_analyses_per_month", "sort_order"] as const).map((k) => <Field key={k} label={k}><Input inputMode="numeric" value={edit[k]} onChange={(e) => setEdit({ ...edit, [k]: Number(e.target.value) || 0 })} /></Field>)}
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />active</label>
          </div>
          <div className="grid grid-cols-2 gap-1 text-sm">{ALL_FEATURES.map((f) => <label key={f} className="flex items-center gap-2"><input type="checkbox" checked={edit.features.includes(f)} onChange={(e) => setEdit({ ...edit, features: e.target.checked ? [...edit.features, f] : edit.features.filter((x: string) => x !== f) })} />{f}</label>)}</div>
          <Button onClick={async () => {
            const body: Any = { ...edit, stripe_price_id: edit.stripe_price_id || null }; delete body.id;
            if (await m.run(() => edit.id ? api.put(`/api/admin/plans/${edit.id}`, body) : api.post("/api/admin/plans", body))) { setEdit(null); reload(); }
          }}>Save</Button>
        </div>}
      </Dialog>
    </div>
  );
}

function Rules() {
  const [rows, setRows] = useState<Any[]>([]);
  const [edit, setEdit] = useState<{ json: string } | null>(null);
  const [history, setHistory] = useState<Any[] | null>(null);
  const m = useMsg();
  const load = () => api.get<Any[]>("/api/admin/rules").then(setRows);
  useEffect(() => { load(); }, []);
  const toEditable = (r: Any) => JSON.stringify({ code: r.code, category: r.category, applies_to: r.applies_to, title: r.title, description: r.description, check_type: r.check_type, params: r.params, severity: r.severity, legal_source: r.legal_source, source_url: r.source_url, effective_date: r.effective_date?.slice(0, 10) ?? null, review_date: r.review_date?.slice(0, 10) ?? null, legal_review_status: r.legal_review_status, is_active: r.is_active, change_note: "" }, null, 2);
  return (
    <div className="space-y-3">
      <Alert tone="warning">Compliance rules are administrative checks with cited sources. Every rule must be reviewed by a qualified Belgian legal professional; saving creates a new version and keeps the previous one as history.</Alert>
      {m.view}
      <Card><Table>
        <THead><tr><TH>Rule</TH><TH>Applies to</TH><TH>Check</TH><TH>Severity</TH><TH>Review</TH><TH /></tr></THead>
        <TBody>{rows.map((r) => (
          <TR key={r.id}><TD><p className="font-mono text-xs font-medium">{r.code} · v{r.version}</p><p className="text-xs text-slate-500">{r.title?.en}</p><p className="text-[11px] text-slate-400">{r.legal_source}</p></TD>
            <TD className="text-xs">{r.applies_to}</TD><TD className="font-mono text-xs">{r.check_type}</TD><TD><Badge tone={r.severity}>{r.severity}</Badge></TD>
            <TD className="text-xs"><Badge tone={r.legal_review_status === "reviewed" ? "verified" : "warning"}>{r.legal_review_status}</Badge>{!r.is_active && <Badge className="ml-1">inactive</Badge>}<p className="text-[11px] text-slate-400">review by {formatDate(r.review_date)}</p></TD>
            <TD><div className="flex gap-1"><Button size="sm" variant="outline" onClick={() => setEdit({ json: toEditable(r) })}>New version</Button><Button size="sm" variant="ghost" onClick={async () => setHistory(await api.get(`/api/admin/rules/${r.code}/history`))}>History</Button></div></TD></TR>
        ))}</TBody>
      </Table></Card>
      <Dialog open={!!edit} onOpenChange={(x) => !x && setEdit(null)} title="Rule version" className="max-w-3xl">
        {edit && <div className="space-y-3">
          <Textarea rows={22} className="font-mono text-xs" value={edit.json} onChange={(e) => setEdit({ json: e.target.value })} />
          <Button onClick={async () => { let body; try { body = JSON.parse(edit.json); } catch { return alert("Invalid JSON"); } if (await m.run(() => api.post("/api/admin/rules", body))) { setEdit(null); load(); } }}>Save as new version</Button>
        </div>}
      </Dialog>
      <Dialog open={!!history} onOpenChange={(x) => !x && setHistory(null)} title="History" className="max-w-2xl">
        <ul className="space-y-2 text-sm">{history?.map((h) => <li key={h.id} className="rounded border p-2"><b>v{h.version}</b> {h.is_current && <Badge tone="verified">current</Badge>} · {formatDate(h.created_at, true)}<p className="text-xs text-slate-500">{h.change_note ?? "initial"}</p></li>)}</ul>
      </Dialog>
    </div>
  );
}

function Logs() {
  const [errors, setErrors] = useState<Any[]>([]);
  const [activity, setActivity] = useState<Any[]>([]);
  useEffect(() => { api.get<Any[]>("/api/admin/errors").then(setErrors); api.get<Any[]>("/api/admin/activity").then(setActivity); }, []);
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card><CardHeader><CardTitle>Errors</CardTitle></CardHeader><Table><TBody>{errors.map((e) => <TR key={e.id}><TD className="whitespace-nowrap text-xs text-slate-500">{formatDate(e.created_at, true)}</TD><TD className="text-xs">{e.source}</TD><TD className="max-w-md break-all font-mono text-[11px]">{e.message}</TD></TR>)}</TBody></Table></Card>
      <Card><CardHeader><CardTitle>Activity (metadata only)</CardTitle></CardHeader><Table><TBody>{activity.map((a) => <TR key={a.id}><TD className="whitespace-nowrap text-xs text-slate-500">{formatDate(a.created_at, true)}</TD><TD className="font-mono text-xs">{a.action}</TD><TD className="text-xs text-slate-400">{a.entity_type}</TD></TR>)}</TBody></Table></Card>
    </div>
  );
}

export default function Admin() {
  const { me } = useSession();
  const [plans, setPlans] = useState<Plan[]>([]);
  const loadPlans = useCallback(() => api.get<Plan[]>("/api/admin/plans").then(setPlans), []);
  useEffect(() => { if (me?.is_platform_admin) loadPlans(); }, [me, loadPlans]);
  if (!me?.is_platform_admin) return <Alert tone="critical">Forbidden</Alert>;
  return (
    <div>
      <PageHeader title="Platform administration" description="Dealership documents are not accessible from this panel." />
      <Tabs defaultValue="overview">
        <TabsList>{["overview", "pilot", "organisations", "users", "plans", "rules", "logs"].map((k) => <TabsTrigger key={k} value={k} className="capitalize">{k}</TabsTrigger>)}</TabsList>
        <TabsContent value="overview"><Overview /></TabsContent>
        <TabsContent value="pilot"><Pilot /></TabsContent>
        <TabsContent value="organisations"><Orgs plans={plans} /></TabsContent>
        <TabsContent value="users"><Users /></TabsContent>
        <TabsContent value="plans"><Plans plans={plans} reload={loadPlans} /></TabsContent>
        <TabsContent value="rules"><Rules /></TabsContent>
        <TabsContent value="logs"><Logs /></TabsContent>
      </Tabs>
    </div>
  );
}
