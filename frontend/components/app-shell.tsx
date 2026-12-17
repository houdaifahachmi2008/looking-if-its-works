"use client";

import { Bell, Car, ClipboardCheck, CreditCard, FileSearch, FileText, Gauge, LogOut, Megaphone, Menu, PlusCircle, ScrollText, Settings, Shield, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { NOTIF, type DictKey } from "@/lib/dictionary";
import { useSession } from "@/lib/session";
import type { Lang } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";
import { Alert } from "./ui/misc";

const NAV: { href: string; key: DictKey; icon: React.ElementType }[] = [
  { href: "/dashboard", key: "nav_dashboard", icon: Gauge },
  { href: "/vehicles", key: "nav_vehicles", icon: Car },
  { href: "/vehicles/new", key: "nav_add_vehicle", icon: PlusCircle },
  { href: "/documents", key: "nav_documents", icon: FileText },
  { href: "/inspections", key: "nav_inspections", icon: FileSearch },
  { href: "/ads", key: "nav_ads", icon: Megaphone },
  { href: "/contracts", key: "nav_contracts", icon: ScrollText },
  { href: "/reports", key: "nav_reports", icon: ClipboardCheck },
  { href: "/settings", key: "nav_settings", icon: Settings },
  { href: "/subscription", key: "nav_subscription", icon: CreditCard },
];

interface Notif { id: string; kind: string; params: Record<string, string | number>; link: string | null; read: boolean; created_at: string }

export function Logo({ dark = false }: { dark?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <div className="flex size-8 items-center justify-center rounded-lg bg-accent text-white"><ClipboardCheck className="size-4.5" /></div>
      <span className={cn("text-[15px] font-semibold tracking-tight", dark ? "text-white" : "text-navy-900")}>AutoCheck <span className="text-accent">AI</span></span>
    </div>
  );
}

export function LangSwitch({ className }: { className?: string }) {
  const { lang, setLang } = useSession();
  return (
    <div className={cn("flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs", className)} role="group" aria-label="Language">
      {(["nl", "fr", "en"] as Lang[]).map((l) => (
        <button key={l} onClick={() => setLang(l)} className={cn("rounded-md px-2 py-1 font-medium uppercase", lang === l ? "bg-navy-900 text-white" : "text-slate-500 hover:text-slate-800")}>{l}</button>
      ))}
    </div>
  );
}

function Notifications() {
  const { lang, t } = useSession();
  const [items, setItems] = useState<Notif[]>([]);
  const [open, setOpen] = useState(false);
  const load = useCallback(() => api.get<Notif[]>("/api/notifications").then(setItems).catch(() => {}), []);
  useEffect(() => { load(); const id = setInterval(load, 15000); return () => clearInterval(id); }, [load]);
  const unread = items.filter((n) => !n.read).length;
  const text = (n: Notif) => (NOTIF[n.kind]?.[lang] ?? n.kind).replace(/\{(\w+)\}/g, (_, k) => String(n.params[k] ?? ""));
  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100" aria-label={t("notifications")}>
        <Bell className="size-5" />
        {unread > 0 && <span className="absolute right-1 top-1 flex size-4 items-center justify-center rounded-full bg-critical text-[10px] font-semibold text-white">{unread}</span>}
      </button>
      {open && (
        <div className="fade-in absolute right-0 z-30 mt-2 w-80 rounded-xl border border-slate-200 bg-white shadow-lg">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
            <span className="text-sm font-semibold">{t("notifications")}</span>
            <button className="text-xs text-accent hover:underline" onClick={() => api.post("/api/notifications/read-all").then(load)}>{t("mark_all_read")}</button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {items.length === 0 && <p className="px-4 py-6 text-center text-sm text-slate-500">{t("none")}</p>}
            {items.map((n) => (
              <Link key={n.id} href={n.link || "#"} onClick={() => setOpen(false)} className={cn("block border-b border-slate-50 px-4 py-2.5 text-sm hover:bg-slate-50", !n.read && "bg-blue-50/40")}>
                <p className="text-slate-800">{text(n)}</p>
                <p className="mt-0.5 text-xs text-slate-400">{formatDate(n.created_at, true)}</p>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { me, org, t, loading, switchOrg, refresh } = useSession();
  const path = usePathname();
  const router = useRouter();
  const [mobile, setMobile] = useState(false);

  useEffect(() => { if (!loading && !me) router.replace(`/login?next=${encodeURIComponent(path)}`); }, [loading, me, path, router]);
  useEffect(() => setMobile(false), [path]);

  if (loading || !me) {
    return <div className="flex h-screen items-center justify-center text-sm text-slate-500">{t("loading")}</div>;
  }
  const isActive = (href: string) => href === "/vehicles" ? path === "/vehicles" || (path.startsWith("/vehicles/") && path !== "/vehicles/new") : path === href || path.startsWith(href + "/");
  const logout = async () => { await api.post("/api/auth/logout"); window.location.href = "/login"; };

  const sidebar = (
    <nav className="flex h-full flex-col bg-navy-900 text-slate-300">
      <div className="flex h-16 items-center px-5"><Link href="/dashboard"><Logo dark /></Link></div>
      {me.organisations.length > 1 ? (
        <div className="px-4 pb-3">
          <select value={org?.id} onChange={(e) => switchOrg(e.target.value)} className="w-full rounded-lg border border-navy-700 bg-navy-800 px-2 py-1.5 text-xs text-white">
            {me.organisations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        </div>
      ) : <p className="truncate px-5 pb-3 text-xs text-slate-400">{org?.name}</p>}
      <div className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {NAV.map(({ href, key, icon: Icon }) => (
          <Link key={href} href={href} className={cn("flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors", isActive(href) ? "bg-navy-700 font-medium text-white" : "hover:bg-navy-800 hover:text-white")}>
            <Icon className="size-4 shrink-0" />{t(key)}
          </Link>
        ))}
        {me.is_platform_admin && (
          <Link href="/admin" className={cn("mt-4 flex items-center gap-3 rounded-lg px-3 py-2 text-sm", path.startsWith("/admin") ? "bg-navy-700 text-white" : "hover:bg-navy-800 hover:text-white")}>
            <Shield className="size-4" />{t("nav_admin")}
          </Link>
        )}
      </div>
      <div className="border-t border-navy-800 p-4">
        <p className="truncate text-sm text-white">{me.full_name || me.email}</p>
        <p className="truncate text-xs text-slate-400">{me.email}</p>
        <button onClick={logout} className="mt-3 flex items-center gap-2 text-xs text-slate-400 hover:text-white"><LogOut className="size-3.5" />{t("logout")}</button>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 lg:block">{sidebar}</aside>
      {mobile && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-navy-950/50" onClick={() => setMobile(false)} />
          <aside className="absolute inset-y-0 left-0 w-72">{sidebar}</aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-10 flex h-16 items-center justify-between border-b border-slate-200 bg-white/90 px-4 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setMobile(true)} aria-label="Menu">{mobile ? <X className="size-5" /> : <Menu className="size-5" />}</button>
          <div className="hidden items-center gap-2 text-sm text-slate-500 lg:flex">
            {org?.is_pilot && <span className="rounded-full bg-accent/10 px-2 py-0.5 text-xs font-semibold text-accent">{org.pilot_ends_at ? `${t("pilot_until")} ${formatDate(org.pilot_ends_at)}` : t("pilot_badge")}</span>}
            {org?.subscription && <span>{org.subscription.plan_name} · {org.subscription.status}</span>}
          </div>
          <div className="flex items-center gap-2"><LangSwitch /><Notifications /></div>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          {!me.email_verified && <Alert tone="warning" className="mb-4">{t("verify_needed")} <button className="font-medium underline" onClick={() => api.post("/api/auth/resend-verification").then(refresh)}>{t("resend")}</button></Alert>}
          {org?.subscription && !org.subscription.usable && <Alert tone="warning" className="mb-4">{t("sub_inactive")} <Link className="font-medium underline" href="/subscription">{t("nav_subscription")}</Link></Alert>}
          {org?.subscription?.in_payment_grace && org.subscription.grace_until && <Alert tone="warning" className="mb-4">{t("grace_warning").replace("{date}", formatDate(org.subscription.grace_until))} <Link className="font-medium underline" href="/subscription">{t("nav_subscription")}</Link></Alert>}
          {!!org?.subscription?.over_vehicle_limit_by && <Alert tone="warning" className="mb-4">{t("over_limit_warning").replace("{n}", String(org.subscription.over_vehicle_limit_by))}</Alert>}
          {org?.is_pilot && org.pilot_ends_at && <p className="mb-4 text-xs text-slate-500 lg:hidden">{t("pilot_badge")} · {t("pilot_until")} {formatDate(org.pilot_ends_at)}</p>}
          {children}
        </main>
      </div>
    </div>
  );
}
