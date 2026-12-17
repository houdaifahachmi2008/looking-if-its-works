"use client";

import { ArrowRight, CheckCircle2, FileSearch, Gauge, Megaphone, ScrollText, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { LangSwitch, Logo } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { SessionProvider, useSession } from "@/lib/session";
import type { Plan } from "@/lib/types";

const COPY = {
  hero: { en: "Every vehicle file checked before you sell.", nl: "Elk voertuigdossier gecontroleerd vóór u verkoopt.", fr: "Chaque dossier vérifié avant la vente." },
  sub: {
    en: "Upload the Car-Pass, registration and inspection documents. AutoCheck AI extracts the data, cross-checks VIN and mileage, flags missing information and produces a professional report — in Dutch, French and English.",
    nl: "Laad Car-Pass, inschrijvingsbewijs en keuringsdocumenten op. AutoCheck AI haalt de gegevens eruit, vergelijkt VIN en kilometerstand, signaleert ontbrekende informatie en maakt een professioneel rapport — in het Nederlands, Frans en Engels.",
    fr: "Chargez le Car-Pass, le certificat d'immatriculation et le contrôle technique. AutoCheck AI extrait les données, compare VIN et kilométrage, signale les informations manquantes et produit un rapport professionnel — en français, néerlandais et anglais.",
  },
  start: { en: "Start free trial", nl: "Gratis proberen", fr: "Essai gratuit" },
  signin: { en: "Sign in", nl: "Aanmelden", fr: "Connexion" },
  pricing: { en: "Pricing", nl: "Prijzen", fr: "Tarifs" },
  month: { en: "/month excl. VAT", nl: "/maand excl. btw", fr: "/mois HTVA" },
  vehicles: { en: "active vehicles", nl: "actieve voertuigen", fr: "véhicules actifs" },
} as const;

const FEATURES = [
  { icon: FileSearch, t: { en: "AI document scanner", nl: "AI-documentscanner", fr: "Scanner IA" }, d: { en: "PDF, scans and photos. OCR, classification and field extraction with confidence scores and page references.", nl: "PDF's, scans en foto's. OCR, classificatie en extractie met betrouwbaarheidsscore en paginaverwijzing.", fr: "PDF, scans et photos. OCR, classification et extraction avec score de fiabilité et page." } },
  { icon: Gauge, t: { en: "Cross-check engine", nl: "Kruiscontrole", fr: "Contrôle croisé" }, d: { en: "Compares VIN, plates, dates, specs and mileage chronology across all documents. Every conflict is shown with its sources.", nl: "Vergelijkt VIN, platen, data, specificaties en kilometerhistoriek over alle documenten heen, met bronvermelding.", fr: "Compare VIN, plaques, dates, spécifications et historique kilométrique, avec les sources." } },
  { icon: ShieldCheck, t: { en: "Belgian compliance checklist", nl: "Belgische compliance-checklist", fr: "Liste de conformité belge" }, d: { en: "Configurable, versioned rules with legal sources: Car-Pass, inspection, warranty, price disclosure.", nl: "Configureerbare regels met wettelijke bronnen: Car-Pass, keuring, garantie, prijsaanduiding.", fr: "Règles configurables avec sources légales : Car-Pass, contrôle technique, garantie, prix." } },
  { icon: Megaphone, t: { en: "Advertisement checker", nl: "Advertentiecontrole", fr: "Contrôle d'annonces" }, d: { en: "Detects contradictions and unsupported claims before you publish, and suggests a corrected text.", nl: "Spoort tegenstrijdigheden en ongestaafde beweringen op vóór publicatie en stelt een correcte tekst voor.", fr: "Détecte contradictions et affirmations non étayées et propose un texte corrigé." } },
  { icon: ScrollText, t: { en: "Contracts & reports", nl: "Contracten & rapporten", fr: "Contrats & rapports" }, d: { en: "Pre-filled sales agreement drafts and downloadable PDF compliance reports per vehicle.", nl: "Vooraf ingevulde verkoopovereenkomsten en PDF-rapporten per voertuig.", fr: "Contrats pré-remplis et rapports PDF par véhicule." } },
];

function Landing() {
  const { lang } = useSession();
  const [plans, setPlans] = useState<Plan[]>([]);
  useEffect(() => { fetch("/api/billing/plans").then((r) => r.ok ? r.json() : []).then(setPlans).catch(() => {}); }, []);
  return (
    <div className="min-h-screen bg-white">
      <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
        <Logo />
        <div className="flex items-center gap-3"><LangSwitch /><Link href="/login" className="text-sm font-medium text-slate-700 hover:text-navy-900">{COPY.signin[lang]}</Link></div>
      </header>
      <section className="bg-navy-900">
        <div className="mx-auto max-w-6xl px-6 py-20 sm:py-28">
          <h1 className="max-w-3xl text-4xl font-semibold tracking-tight text-white sm:text-5xl">{COPY.hero[lang]}</h1>
          <p className="mt-5 max-w-2xl text-lg text-slate-300">{COPY.sub[lang]}</p>
          <div className="mt-8 flex gap-3">
            <Button asChild variant="accent" size="lg"><Link href="/register">{COPY.start[lang]}<ArrowRight /></Link></Button>
            <Button asChild variant="outline" size="lg" className="border-navy-600 bg-transparent text-white hover:bg-navy-800"><Link href="/login">{COPY.signin[lang]}</Link></Button>
          </div>
        </div>
      </section>
      <section className="mx-auto grid max-w-6xl gap-6 px-6 py-16 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((f) => (
          <div key={f.t.en} className="rounded-xl border border-slate-200 p-6">
            <f.icon className="size-6 text-accent" />
            <h3 className="mt-3 font-semibold text-navy-900">{f.t[lang]}</h3>
            <p className="mt-1.5 text-sm text-slate-600">{f.d[lang]}</p>
          </div>
        ))}
      </section>
      {plans.length > 0 && (
        <section className="border-t border-slate-100 bg-slate-50">
          <div className="mx-auto max-w-6xl px-6 py-16">
            <h2 className="text-2xl font-semibold text-navy-900">{COPY.pricing[lang]}</h2>
            <div className="mt-8 grid gap-6 md:grid-cols-3">
              {plans.map((p) => (
                <div key={p.code} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                  <h3 className="font-semibold text-navy-900">{p.name}</h3>
                  <p className="mt-2 text-3xl font-semibold text-navy-900">€{(p.price_cents / 100).toFixed(0)}<span className="text-sm font-normal text-slate-500">{COPY.month[lang]}</span></p>
                  <p className="mt-2 flex items-center gap-2 text-sm text-slate-600"><CheckCircle2 className="size-4 text-verified" />{p.max_active_vehicles} {COPY.vehicles[lang]}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}
      <footer className="border-t border-slate-100 py-8 text-center text-xs text-slate-400">© {new Date().getFullYear()} AutoCheck AI</footer>
    </div>
  );
}

export default function Home() {
  return <SessionProvider><Landing /></SessionProvider>;
}
