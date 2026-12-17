"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, ApiError, getOrgId, setOrgId } from "./api";
import { dict, errorText, type DictKey } from "./dictionary";
import type { Lang, Me, OrgSummary } from "./types";

interface SessionCtx {
  me: Me | null;
  loading: boolean;
  org: OrgSummary | null;
  lang: Lang;
  setLang: (l: Lang) => void;
  switchOrg: (id: string) => void;
  refresh: () => Promise<void>;
  t: (k: DictKey) => string;
  err: (e: unknown) => string;
  has: (feature: string) => boolean;
}

const Ctx = createContext<SessionCtx | null>(null);

function initialLang(): Lang {
  if (typeof window === "undefined") return "nl";
  const s = window.localStorage.getItem("ac_lang");
  if (s === "nl" || s === "fr" || s === "en") return s;
  const n = navigator.language.slice(0, 2);
  return n === "fr" ? "fr" : n === "en" ? "en" : "nl";
}

export function SessionProvider({ children, requireAuth = false }: { children: React.ReactNode; requireAuth?: boolean }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(requireAuth);
  const [lang, setLangState] = useState<Lang>("nl");
  const [orgId, setOrg] = useState<string | null>(null);

  useEffect(() => { setLangState(initialLang()); setOrg(getOrgId()); }, []);

  const refresh = useCallback(async () => {
    try {
      const m = await api.get<Me>("/api/auth/me");
      setMe(m);
      const stored = getOrgId();
      const valid = m.organisations.find((o) => o.id === stored) ?? m.organisations[0];
      if (valid) { setOrgId(valid.id); setOrg(valid.id); }
      if (!window.localStorage.getItem("ac_lang")) setLangState(m.language);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) throw e;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { if (requireAuth) refresh(); }, [requireAuth, refresh]);

  const value = useMemo<SessionCtx>(() => {
    const org = me?.organisations.find((o) => o.id === orgId) ?? me?.organisations[0] ?? null;
    return {
      me, loading, org, lang,
      setLang: (l) => {
        window.localStorage.setItem("ac_lang", l);
        setLangState(l);
        if (me) api.patch("/api/auth/me", { language: l }).catch(() => {});
      },
      switchOrg: (id) => { setOrgId(id); setOrg(id); window.location.href = "/dashboard"; },
      refresh,
      t: (k) => dict[k]?.[lang] ?? k,
      err: (e) => (e instanceof ApiError ? errorText(e.detail, lang) : errorText("internal_error", lang)),
      has: (f) => !!org?.subscription?.usable && !!org.subscription.features.includes(f),
    };
  }, [me, loading, orgId, lang, refresh]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useSession outside provider");
  return c;
}
