"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";

function Login() {
  const { t, err } = useSession();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await api.post("/api/auth/login", { email, password });
      const next = params.get("next");
      window.location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";
    } catch (e2) { setError(err(e2)); setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-lg font-semibold text-navy-900">{t("login_title")}</h1>
      {params.get("verified") && <Alert tone="success">{t("email_verified")}</Alert>}
      {error && <Alert tone="critical">{error}</Alert>}
      <Field label={t("email")}><Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
      <Field label={t("password")}><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
      <Button type="submit" className="w-full" disabled={busy}>{t("login")}</Button>
      <div className="flex justify-between text-sm">
        <Link href="/forgot-password" className="text-accent hover:underline">{t("forgot")}</Link>
        <Link href="/register" className="text-slate-600 hover:underline">{t("no_account")} <span className="text-accent">{t("register")}</span></Link>
      </div>
    </form>
  );
}

export default function Page() { return <Suspense><Login /></Suspense>; }
