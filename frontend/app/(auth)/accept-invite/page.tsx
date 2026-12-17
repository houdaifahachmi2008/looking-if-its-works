"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { api, setOrgId } from "@/lib/api";
import { useSession } from "@/lib/session";

interface Info { organisation_name: string; email: string; role: string; account_exists: boolean }

function Accept() {
  const { t, err } = useSession();
  const token = useSearchParams().get("token") || "";
  const [info, setInfo] = useState<Info | null>(null);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { api.get<Info>(`/api/auth/invitations/${encodeURIComponent(token)}`).then(setInfo).catch((e) => setError(err(e))); }, [token]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const r = await api.post<{ organisation_id: string }>("/api/auth/invitations/accept", { token, full_name: name, password });
      setOrgId(r.organisation_id);
      window.location.href = "/dashboard";
    } catch (e2) { setError(err(e2)); }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-lg font-semibold text-navy-900">{t("accept_invite")}{info ? `: ${info.organisation_name}` : ""}</h1>
      {error && <Alert tone="critical">{error}</Alert>}
      {info && <>
        <p className="text-sm text-slate-600">{info.email}</p>
        {!info.account_exists && <Field label={t("full_name")}><Input required value={name} onChange={(e) => setName(e.target.value)} /></Field>}
        <Field label={t("password")} hint={info.account_exists ? undefined : t("password_hint")}><Input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button className="w-full">{t("accept_invite")}</Button>
      </>}
    </form>
  );
}
export default function Page() { return <Suspense><Accept /></Suspense>; }
