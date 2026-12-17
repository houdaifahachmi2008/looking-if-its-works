"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { Alert, Spinner } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";

function Verify() {
  const { t, err } = useSession();
  const token = useSearchParams().get("token") || "";
  const [state, setState] = useState<"busy" | "ok" | { error: unknown }>("busy");
  const once = useRef(false);  // the token is single-use: submit exactly once
  useEffect(() => {
    if (once.current) return;
    once.current = true;
    api.post("/api/auth/verify-email", { token }).then(() => setState("ok")).catch((e) => setState({ error: e }));
  }, [token]);
  if (state === "busy") return <Spinner />;
  return (
    <div className="space-y-4">
      {state === "ok" ? <Alert tone="success">{t("email_verified")}</Alert> : <Alert tone="critical">{err(state.error)}</Alert>}
      <Link href="/login" className="text-sm text-accent">{t("login")}</Link>
    </div>
  );
}
export default function Page() { return <Suspense><Verify /></Suspense>; }
