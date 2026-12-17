"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function Register() {
  const { t, err, lang } = useSession();
  const [f, setF] = useState({ full_name: "", organisation_name: "", email: "", password: "", pilot_code: "" });
  const [pilotMode, setPilotMode] = useState(false);
  useEffect(() => { api.get<{ pilot_mode: boolean }>("/api/auth/signup-mode").then((r) => setPilotMode(r.pilot_mode)).catch(() => {}); }, []);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await api.post("/api/auth/register", { ...f, pilot_code: f.pilot_code || null, language: lang });
      setDone(true);
    } catch (e2) { setError(err(e2)); } finally { setBusy(false); }
  };
  if (done) return <div className="space-y-4"><Alert tone="success">{t("check_inbox")}</Alert><Link className="text-sm text-accent" href="/login">{t("login")}</Link></div>;
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-lg font-semibold text-navy-900">{t("register_title")}</h1>
      {error && <Alert tone="critical">{error}</Alert>}
      <Field label={t("full_name")}><Input required value={f.full_name} onChange={set("full_name")} autoComplete="name" /></Field>
      <Field label={t("org_name")}><Input required minLength={2} value={f.organisation_name} onChange={set("organisation_name")} autoComplete="organization" /></Field>
      <Field label={t("email")}><Input type="email" required value={f.email} onChange={set("email")} autoComplete="email" /></Field>
      <Field label={t("password")} hint={t("password_hint")}><Input type="password" required minLength={10} value={f.password} onChange={set("password")} autoComplete="new-password" /></Field>
      {pilotMode && <Field label={t("pilot_code")} hint={t("pilot_code_hint")}><Input required value={f.pilot_code} onChange={set("pilot_code")} autoComplete="off" /></Field>}
      <Button type="submit" className="w-full" disabled={busy}>{t("register")}</Button>
      <p className="text-sm text-slate-600">{t("have_account")} <Link className="text-accent hover:underline" href="/login">{t("login")}</Link></p>
    </form>
  );
}
