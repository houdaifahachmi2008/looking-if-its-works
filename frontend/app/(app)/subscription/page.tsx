"use client";

import { Check } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, PageHeader, Skeleton } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Plan } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";

interface Sub { status: string | null; usable: boolean; plan: Plan | null; trial_ends_at: string | null; current_period_end: string | null; cancel_at_period_end: boolean; active_vehicles: number; stripe_configured: boolean; has_billing_account: boolean }

export default function Subscription() {
  const { t, err, org } = useSession();
  const [sub, setSub] = useState<Sub | null>(null);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    api.get<Sub>("/api/billing/subscription").then(setSub);
    api.get<Plan[]>("/api/billing/plans").then(setPlans);
    const p = new URLSearchParams(window.location.search);
    if (p.get("checkout") === "success") setNotice("Stripe checkout completed – the subscription becomes active once Stripe confirms the payment (webhook).");
  }, []);
  const owner = org?.role === "owner";
  const go = async (fn: () => Promise<{ url: string }>) => { setError(""); try { window.location.href = (await fn()).url; } catch (e) { setError(err(e)); } };
  if (!sub) return <Skeleton className="h-64" />;
  return (
    <div className="space-y-5">
      <PageHeader title={t("nav_subscription")} actions={owner && sub.has_billing_account && <Button variant="outline" onClick={() => go(() => api.post("/api/billing/portal"))}>{t("manage_billing")}</Button>} />
      {!sub.stripe_configured && <Alert tone="warning">{t("stripe_missing")}</Alert>}
      {!sub.usable && <Alert tone="critical">{t("sub_inactive")}</Alert>}
      {notice && <Alert tone="success">{notice}</Alert>}
      {error && <Alert tone="critical">{error}</Alert>}
      <Card><CardContent className="flex flex-wrap items-center gap-6 py-5">
        <div><p className="text-xs text-slate-500">{t("current_plan")}</p><p className="text-lg font-semibold text-navy-900">{sub.plan?.name ?? "–"}</p></div>
        <div><p className="text-xs text-slate-500">{t("status")}</p><p className="font-medium">{sub.status}{sub.cancel_at_period_end ? " (cancels at period end)" : ""}</p></div>
        {sub.trial_ends_at && sub.status === "trialing" && <div><p className="text-xs text-slate-500">{t("trial_until")}</p><p className="font-medium">{formatDate(sub.trial_ends_at)}</p></div>}
        {sub.current_period_end && <div><p className="text-xs text-slate-500">Period end</p><p className="font-medium">{formatDate(sub.current_period_end)}</p></div>}
        <div><p className="text-xs text-slate-500">{t("active_vehicles")}</p><p className="font-medium">{sub.active_vehicles} / {sub.plan?.max_active_vehicles ?? "–"}</p></div>
      </CardContent></Card>
      <div className="grid gap-4 md:grid-cols-3">
        {plans.map((p) => {
          const current = sub.plan?.code === p.code;
          return (
            <Card key={p.id} className={cn(current && "ring-2 ring-accent")}>
              <CardHeader><CardTitle>{p.name}</CardTitle><p className="text-2xl font-semibold text-navy-900">€{(p.price_cents / 100).toFixed(0)}<span className="text-sm font-normal text-slate-500"> {t("per_month")}</span></p></CardHeader>
              <CardContent className="space-y-3">
                <ul className="space-y-1.5 text-sm text-slate-700">
                  <li className="flex gap-2"><Check className="size-4 text-verified" />{p.max_active_vehicles} {t("active_vehicles").toLowerCase()}</li>
                  <li className="flex gap-2"><Check className="size-4 text-verified" />{p.max_members} {t("employees").toLowerCase()}</li>
                  <li className="flex gap-2"><Check className="size-4 text-verified" />{p.max_ai_analyses_per_month} {t("analyses_month").toLowerCase()}</li>
                  {p.features.map((f) => <li key={f} className="flex gap-2"><Check className="size-4 text-verified" />{t(`feat_${f}` as "feat_contracts")}</li>)}
                </ul>
                {owner && <Button className="w-full" variant={current ? "outline" : "default"} disabled={!sub.stripe_configured || (current && sub.status === "active")} onClick={() => go(() => api.post("/api/billing/checkout", { plan_code: p.code }))}>{current && sub.status === "active" ? t("current_plan") : t("choose_plan")}</Button>}
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
