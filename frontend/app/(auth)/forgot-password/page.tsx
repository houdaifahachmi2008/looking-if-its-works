"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function Forgot() {
  const { t, err } = useSession();
  const [email, setEmail] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try { await api.post("/api/auth/forgot-password", { email }); setDone(true); } catch (e2) { setError(err(e2)); }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-lg font-semibold text-navy-900">{t("reset_title")}</h1>
      {done ? <Alert tone="success">{t("reset_sent")}</Alert> : <>
        {error && <Alert tone="critical">{error}</Alert>}
        <Field label={t("email")}><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Button className="w-full">{t("reset_title")}</Button>
      </>}
      <Link className="block text-sm text-accent" href="/login">{t("back")}</Link>
    </form>
  );
}
