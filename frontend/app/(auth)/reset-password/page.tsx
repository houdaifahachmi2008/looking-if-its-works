"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";

function Reset() {
  const { t, err } = useSession();
  const token = useSearchParams().get("token") || "";
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try { await api.post("/api/auth/reset-password", { token, password }); window.location.href = "/login?verified=1"; }
    catch (e2) { setError(err(e2)); }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-lg font-semibold text-navy-900">{t("reset_title")}</h1>
      {error && <Alert tone="critical">{error}</Alert>}
      <Field label={t("new_password")} hint={t("password_hint")}><Input type="password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" /></Field>
      <Button className="w-full">{t("save")}</Button>
    </form>
  );
}
export default function Page() { return <Suspense><Reset /></Suspense>; }
