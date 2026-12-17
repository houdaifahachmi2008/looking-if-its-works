import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset", {
  variants: {
    tone: {
      neutral: "bg-slate-50 text-slate-700 ring-slate-200",
      critical: "bg-red-50 text-red-700 ring-red-200",
      warning: "bg-amber-50 text-amber-800 ring-amber-200",
      info: "bg-blue-50 text-blue-700 ring-blue-200",
      verified: "bg-emerald-50 text-emerald-700 ring-emerald-200",
      navy: "bg-navy-900 text-white ring-navy-900",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export function Badge({ className, tone, ...p }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...p} />;
}
