"use client";

import { AppShell } from "@/components/app-shell";
import { SessionProvider } from "@/lib/session";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <SessionProvider requireAuth><AppShell>{children}</AppShell></SessionProvider>;
}
