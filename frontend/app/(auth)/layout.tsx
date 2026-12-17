"use client";

import Link from "next/link";
import { LangSwitch, Logo } from "@/components/app-shell";
import { SessionProvider } from "@/lib/session";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <SessionProvider>
      <div className="flex min-h-screen flex-col bg-slate-50">
        <header className="flex h-16 items-center justify-between px-6"><Link href="/"><Logo /></Link><LangSwitch /></header>
        <main className="flex flex-1 items-start justify-center px-4 pt-8 sm:pt-16">
          <div className="fade-in w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">{children}</div>
        </main>
      </div>
    </SessionProvider>
  );
}
