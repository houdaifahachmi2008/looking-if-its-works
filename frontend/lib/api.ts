"use client";

export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

const ORG_KEY = "ac_org";

export function getOrgId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ORG_KEY);
}

export function setOrgId(id: string | null) {
  if (id) window.localStorage.setItem(ORG_KEY, id);
  else window.localStorage.removeItem(ORG_KEY);
}

function headers(extra?: HeadersInit, json = true): HeadersInit {
  const h: Record<string, string> = { "X-AutoCheck-Client": "web" };
  const org = getOrgId();
  if (org) h["X-Organisation-Id"] = org;
  if (json) h["Content-Type"] = "application/json";
  return { ...h, ...(extra as Record<string, string>) };
}

async function handle<T>(res: Response): Promise<T> {
  if (res.ok) {
    const ct = res.headers.get("content-type") || "";
    return (ct.includes("application/json") ? res.json() : (res.blob() as unknown)) as Promise<T>;
  }
  let detail = `http_${res.status}`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") detail = body.detail;
  } catch { /* not json */ }
  if (res.status === 401 && typeof window !== "undefined" && !window.location.pathname.match(/^\/(login|register|forgot|reset|verify|accept|$)/)) {
    window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
  }
  throw new ApiError(res.status, detail);
}

export const api = {
  get: <T,>(url: string) => fetch(url, { headers: headers(), credentials: "same-origin", cache: "no-store" }).then(handle<T>),
  post: <T,>(url: string, body?: unknown) =>
    fetch(url, { method: "POST", headers: headers(), credentials: "same-origin", body: body === undefined ? undefined : JSON.stringify(body) }).then(handle<T>),
  patch: <T,>(url: string, body: unknown) =>
    fetch(url, { method: "PATCH", headers: headers(), credentials: "same-origin", body: JSON.stringify(body) }).then(handle<T>),
  put: <T,>(url: string, body: unknown) =>
    fetch(url, { method: "PUT", headers: headers(), credentials: "same-origin", body: JSON.stringify(body) }).then(handle<T>),
  del: <T,>(url: string) => fetch(url, { method: "DELETE", headers: headers(), credentials: "same-origin" }).then(handle<T>),
  upload: <T,>(url: string, form: FormData) =>
    fetch(url, { method: "POST", headers: headers(undefined, false), credentials: "same-origin", body: form }).then(handle<T>),
  /** Download a protected file through the authenticated API and save it. */
  download: async (url: string, filename: string) => {
    const blob = await fetch(url, { headers: headers(), credentials: "same-origin" }).then(handle<Blob>);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  },
  // `type` forces the blob's MIME type instead of trusting the response header, so a
  // preview can only ever be rendered as the kind of file the backend validated.
  blobUrl: async (url: string, type?: string) => {
    const blob = await fetch(url, { headers: headers(), credentials: "same-origin" }).then(handle<Blob>);
    return URL.createObjectURL(type ? new Blob([blob], { type }) : blob);
  },
};
