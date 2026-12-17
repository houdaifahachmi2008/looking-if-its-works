"use client";

import { useEffect } from "react";

/** Sends uncaught browser errors to the backend (/api/client-errors -> error log + Sentry when configured).
 *  Only the message, page path (no query string) and a stack excerpt are sent; the backend masks e-mail
 *  addresses and long numbers. At most 5 reports per page load. */
let sent = 0;
export function reportClientError(message: string, stack?: string, digest?: string) {
  if (sent >= 5 || typeof window === "undefined") return;
  sent += 1;
  const body = JSON.stringify({ message: message.slice(0, 2000), source: window.location.pathname.slice(0, 300),
    stack: stack?.slice(0, 4000) ?? null, digest: digest ?? null });
  fetch("/api/client-errors", { method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: true }).catch(() => {});
}

export function ErrorReporter() {
  useEffect(() => {
    const onError = (e: ErrorEvent) => reportClientError(e.message || "window.onerror", e.error?.stack);
    const onRejection = (e: PromiseRejectionEvent) => {
      const r = e.reason;
      if (r && typeof r === "object" && "status" in r) return; // handled API errors (ApiError) are not bugs
      reportClientError(r instanceof Error ? r.message : String(r), r instanceof Error ? r.stack : undefined);
    };
    window.addEventListener("error", onError);
    window.addEventListener("unhandledrejection", onRejection);
    return () => { window.removeEventListener("error", onError); window.removeEventListener("unhandledrejection", onRejection); };
  }, []);
  return null;
}
