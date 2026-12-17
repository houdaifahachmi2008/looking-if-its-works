import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatKm(n?: number | null) {
  return n == null ? "–" : `${n.toLocaleString("nl-BE")} km`;
}

export function formatEuro(n?: number | null) {
  return n == null ? "–" : new Intl.NumberFormat("nl-BE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(n);
}

export function formatDate(s?: string | null, withTime = false) {
  if (!s) return "–";
  const d = new Date(s);
  return withTime ? d.toLocaleString("nl-BE", { dateStyle: "short", timeStyle: "short" }) : d.toLocaleDateString("nl-BE");
}

export function formatBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function vehicleLabel(v: { brand?: string | null; model?: string | null; reference?: string }) {
  return [v.brand, v.model].filter(Boolean).join(" ") || v.reference || "";
}

export function formatPlate(p?: string | null) {
  if (!p) return "–";
  return /^[1-9][A-Z]{3}\d{3}$/.test(p) ? `${p[0]}-${p.slice(1, 4)}-${p.slice(4)}` : p;
}
