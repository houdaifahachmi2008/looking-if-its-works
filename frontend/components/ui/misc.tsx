import { AlertTriangle, CheckCircle2, Info, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-slate-200/70", className)} />;
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("size-4 animate-spin", className)} />;
}

export function Alert({ tone = "info", children, className }: { tone?: "info" | "warning" | "critical" | "success"; children: React.ReactNode; className?: string }) {
  const map = {
    info: ["bg-blue-50 text-blue-900 ring-blue-200", Info],
    warning: ["bg-amber-50 text-amber-900 ring-amber-200", AlertTriangle],
    critical: ["bg-red-50 text-red-900 ring-red-200", AlertTriangle],
    success: ["bg-emerald-50 text-emerald-900 ring-emerald-200", CheckCircle2],
  } as const;
  const [cls, Icon] = map[tone];
  return (
    <div className={cn("flex gap-2.5 rounded-lg px-3.5 py-2.5 text-sm ring-1 ring-inset", cls, className)} role={tone === "critical" ? "alert" : "status"}>
      <Icon className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function EmptyState({ icon: Icon, title, children }: { icon: React.ElementType; title: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      <div className="rounded-full bg-slate-100 p-3"><Icon className="size-5 text-slate-500" /></div>
      <p className="text-sm font-medium text-slate-700">{title}</p>
      {children}
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-navy-900 sm:text-2xl">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
