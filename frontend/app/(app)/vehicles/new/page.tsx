"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { fromDraft, VehicleForm, type VehicleDraft } from "@/components/vehicle-form";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Alert, PageHeader } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Vehicle } from "@/lib/types";

export default function NewVehicle() {
  const { t, err } = useSession();
  const router = useRouter();
  const [d, setD] = useState<VehicleDraft>({ status: "purchased" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true); setError("");
    try {
      const body = Object.fromEntries(Object.entries(fromDraft(d)).filter(([, v]) => v !== null));
      const v = await api.post<Vehicle>("/api/vehicles", body);
      router.push(`/vehicles/${v.id}?tab=documents`);
    } catch (e) { setError(err(e)); setBusy(false); }
  };
  return (
    <div>
      <PageHeader title={t("nav_add_vehicle")} description={t("new_vehicle_hint")} />
      <Card><CardContent className="space-y-5 py-6">
        {error && <Alert tone="critical">{error}</Alert>}
        <VehicleForm value={d} onChange={setD} />
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => router.back()}>{t("cancel")}</Button><Button onClick={submit} disabled={busy}>{t("create_vehicle")}</Button></div>
      </CardContent></Card>
    </div>
  );
}
