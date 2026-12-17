"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { Alert, PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { AuditEntry, Lang } from "@/lib/types";
import { formatDate } from "@/lib/utils";

const ORG_KEYS = ["name", "legal_name", "enterprise_number", "vat_number", "address_line", "postal_code", "city", "country", "phone", "email"] as const;
type Msg = { tone: "critical" | "success"; text: string } | null;

function useAction() {
  const { err, t } = useSession();
  const [msg, setMsg] = useState<Msg>(null);
  const run = async (fn: () => Promise<unknown>, ok = t("saved")) => { setMsg(null); try { await fn(); setMsg({ tone: "success", text: ok }); return true; } catch (e) { setMsg({ tone: "critical", text: err(e) }); return false; } };
  return { msg, run, view: msg && <Alert tone={msg.tone}>{msg.text}</Alert> };
}

function OrgTab({ canEdit }: { canEdit: boolean }) {
  const { t, refresh } = useSession();
  const [o, setO] = useState<Record<string, string>>({});
  const a = useAction();
  useEffect(() => { api.get<Record<string, string | null>>("/api/organisation").then((x) => setO(Object.fromEntries(Object.entries(x).map(([k, v]) => [k, v ?? ""])))); }, []);
  const labels: Record<string, string> = { name: t("org_name"), legal_name: t("legal_name"), enterprise_number: t("enterprise_number"), vat_number: t("vat_number"), address_line: t("address"), postal_code: t("postal_code"), city: t("city"), country: "Country (ISO)", phone: t("phone"), email: t("email") };
  return (
    <Card><CardContent className="space-y-4 py-6">
      {a.view}
      <div className="grid gap-4 sm:grid-cols-2">
        {ORG_KEYS.map((k) => <Field key={k} label={labels[k]}><Input disabled={!canEdit} value={o[k] ?? ""} onChange={(e) => setO({ ...o, [k]: e.target.value })} /></Field>)}
        <Field label={t("default_language")}><Select disabled={!canEdit} value={o.default_language ?? "nl"} onChange={(e) => setO({ ...o, default_language: e.target.value })}>{["nl", "fr", "en"].map((l) => <option key={l} value={l}>{l.toUpperCase()}</option>)}</Select></Field>
      </div>
      {canEdit && <div className="flex justify-end"><Button onClick={() => a.run(async () => { const body = Object.fromEntries([...ORG_KEYS, "default_language"].map((k) => [k, o[k] ? o[k] : null])); body.name = o.name; await api.patch("/api/organisation", body); await refresh(); })}>{t("save")}</Button></div>}
    </CardContent></Card>
  );
}

interface Member { id: string; email: string; full_name: string; role: string; joined_at: string; last_login_at: string | null }
interface Invite { id: string; email: string; role: string; expires_at: string }

function TeamTab({ myRole }: { myRole: string }) {
  const { t, me } = useSession();
  const [members, setMembers] = useState<Member[]>([]);
  const [invites, setInvites] = useState<Invite[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("employee");
  const a = useAction();
  const admin = myRole !== "employee";
  const load = useCallback(() => { api.get<Member[]>("/api/organisation/members").then(setMembers); if (admin) api.get<Invite[]>("/api/organisation/invitations").then(setInvites); }, [admin]);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="space-y-4">
      {a.view}
      {admin && <Card><CardHeader><CardTitle>{t("invite")}</CardTitle></CardHeader><CardContent className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Field label={t("email")} className="flex-1"><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label={t("role")}><Select value={role} onChange={(e) => setRole(e.target.value)}><option value="employee">{t("role_employee")}</option><option value="admin">{t("role_admin")}</option></Select></Field>
        <Button onClick={async () => { if (await a.run(() => api.post("/api/organisation/invitations", { email, role }))) { setEmail(""); load(); } }}>{t("invite")}</Button>
      </CardContent></Card>}
      <Card><Table>
        <THead><tr><TH>{t("full_name")}</TH><TH>{t("email")}</TH><TH>{t("role")}</TH><TH className="hidden md:table-cell">Last login</TH><TH /></tr></THead>
        <TBody>{members.map((m) => (
          <TR key={m.id}>
            <TD className="font-medium">{m.full_name}</TD><TD>{m.email}</TD>
            <TD>{myRole === "owner" && m.email !== me?.email
              ? <Select className="h-8 w-36" value={m.role} onChange={(e) => a.run(async () => { await api.patch(`/api/organisation/members/${m.id}`, { role: e.target.value }); load(); })}>{["owner", "admin", "employee"].map((r) => <option key={r} value={r}>{t(`role_${r}` as "role_owner")}</option>)}</Select>
              : <Badge>{t(`role_${m.role}` as "role_owner")}</Badge>}</TD>
            <TD className="hidden text-xs text-slate-500 md:table-cell">{formatDate(m.last_login_at, true)}</TD>
            <TD className="text-right">{admin && m.email !== me?.email && m.role !== "owner" && <Button size="sm" variant="ghost" onClick={() => confirm(`${t("delete")} ${m.email}?`) && a.run(async () => { await api.del(`/api/organisation/members/${m.id}`); load(); })}>{t("delete")}</Button>}</TD>
          </TR>
        ))}</TBody>
      </Table></Card>
      {admin && invites.length > 0 && <Card><CardHeader><CardTitle>{t("pending_invites")}</CardTitle></CardHeader><Table><TBody>{invites.map((i) => (
        <TR key={i.id}><TD>{i.email}</TD><TD>{t(`role_${i.role}` as "role_owner")}</TD><TD className="text-xs text-slate-500">→ {formatDate(i.expires_at)}</TD>
          <TD className="text-right"><Button size="sm" variant="ghost" onClick={() => a.run(async () => { await api.del(`/api/organisation/invitations/${i.id}`); load(); })}>{t("cancel")}</Button></TD></TR>
      ))}</TBody></Table></Card>}
    </div>
  );
}

function ProfileTab() {
  const { t, me, refresh, setLang } = useSession();
  const [name, setName] = useState(me?.full_name ?? "");
  const [language, setLanguage] = useState<Lang>(me?.language ?? "nl");
  const [cur, setCur] = useState("");
  const [pw, setPw] = useState("");
  const a = useAction();
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="lg:col-span-2">{a.view}</div>
      <Card><CardHeader><CardTitle>{t("profile")}</CardTitle></CardHeader><CardContent className="space-y-3">
        <Field label={t("full_name")}><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label={t("language")}><Select value={language} onChange={(e) => setLanguage(e.target.value as Lang)}>{["nl", "fr", "en"].map((l) => <option key={l} value={l}>{l.toUpperCase()}</option>)}</Select></Field>
        <Button onClick={() => a.run(async () => { await api.patch("/api/auth/me", { full_name: name, language }); setLang(language); await refresh(); })}>{t("save")}</Button>
      </CardContent></Card>
      <Card><CardHeader><CardTitle>{t("change_password")}</CardTitle></CardHeader><CardContent className="space-y-3">
        <Field label={t("current_password")}><Input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} /></Field>
        <Field label={t("new_password")} hint={t("password_hint")}><Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <div className="flex flex-wrap gap-2">
          <Button onClick={async () => { if (await a.run(() => api.post("/api/auth/change-password", { current_password: cur, new_password: pw }))) { setCur(""); setPw(""); } }}>{t("change_password")}</Button>
          <Button variant="outline" onClick={() => a.run(async () => { await api.post("/api/auth/logout-all"); window.location.href = "/login"; })}>{t("logout_all")}</Button>
        </div>
      </CardContent></Card>
    </div>
  );
}

function PrivacyTab({ myRole }: { myRole: string }) {
  const { t, org } = useSession();
  const [confirmName, setConfirmName] = useState("");
  const [pw, setPw] = useState("");
  const [accPw, setAccPw] = useState("");
  const a = useAction();
  return (
    <div className="space-y-4">
      {a.view}
      {myRole === "owner" && <>
        <Card><CardHeader><CardTitle>{t("export_data")}</CardTitle></CardHeader><CardContent className="space-y-3">
          <p className="text-sm text-slate-600">{t("export_hint")}</p>
          <Button variant="outline" onClick={() => a.run(() => api.download("/api/organisation/export", "autocheck-export.zip"), t("download"))}>{t("export_data")}</Button>
        </CardContent></Card>
        <Card className="border-red-200"><CardHeader><CardTitle className="text-critical">{t("delete_org")}</CardTitle></CardHeader><CardContent className="space-y-3">
          <p className="text-sm text-slate-600">{t("delete_org_hint")}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={`${t("org_name")}: ${org?.name}`}><Input value={confirmName} onChange={(e) => setConfirmName(e.target.value)} /></Field>
            <Field label={t("password")}><Input type="password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          </div>
          <Button variant="destructive" disabled={confirmName !== org?.name || !pw} onClick={async () => { if (await a.run(() => api.post("/api/organisation/delete", { confirm_name: confirmName, password: pw }))) window.location.href = "/"; }}>{t("delete_org")}</Button>
        </CardContent></Card>
      </>}
      <Card><CardHeader><CardTitle>{t("delete")} account</CardTitle></CardHeader><CardContent className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Field label={t("password")}><Input type="password" value={accPw} onChange={(e) => setAccPw(e.target.value)} /></Field>
        <Button variant="destructive" disabled={!accPw} onClick={async () => { if (confirm("?") && await a.run(() => api.post("/api/organisation/account/delete", { password: accPw }))) window.location.href = "/"; }}>{t("delete")}</Button>
      </CardContent></Card>
    </div>
  );
}

function AuditTab() {
  const { t } = useSession();
  const [rows, setRows] = useState<AuditEntry[]>([]);
  useEffect(() => { api.get<AuditEntry[]>("/api/organisation/audit-logs?limit=300").then(setRows); }, []);
  return (
    <Card><Table>
      <THead><tr><TH>{t("date")}</TH><TH>{t("user")}</TH><TH>{t("actions")}</TH><TH className="hidden lg:table-cell">Details</TH></tr></THead>
      <TBody>{rows.map((r) => (
        <TR key={r.id}><TD className="whitespace-nowrap text-xs text-slate-500">{formatDate(r.created_at, true)}</TD><TD>{r.user ?? "system"}</TD><TD className="font-mono text-xs">{r.action}</TD>
          <TD className="hidden max-w-md truncate font-mono text-[11px] text-slate-500 lg:table-cell">{JSON.stringify(r.details)}</TD></TR>
      ))}</TBody>
    </Table></Card>
  );
}

export default function Settings() {
  const { t, org } = useSession();
  const role = org?.role ?? "employee";
  return (
    <div>
      <PageHeader title={t("nav_settings")} />
      <Tabs defaultValue="organisation">
        <TabsList>
          <TabsTrigger value="organisation">{t("organisation")}</TabsTrigger>
          <TabsTrigger value="team">{t("team")}</TabsTrigger>
          <TabsTrigger value="profile">{t("profile")}</TabsTrigger>
          <TabsTrigger value="privacy">{t("privacy")}</TabsTrigger>
          {role !== "employee" && <TabsTrigger value="audit">{t("audit_log")}</TabsTrigger>}
        </TabsList>
        <TabsContent value="organisation"><OrgTab canEdit={role !== "employee"} /></TabsContent>
        <TabsContent value="team"><TeamTab myRole={role} /></TabsContent>
        <TabsContent value="profile"><ProfileTab /></TabsContent>
        <TabsContent value="privacy"><PrivacyTab myRole={role} /></TabsContent>
        {role !== "employee" && <TabsContent value="audit"><AuditTab /></TabsContent>}
      </Tabs>
    </div>
  );
}
