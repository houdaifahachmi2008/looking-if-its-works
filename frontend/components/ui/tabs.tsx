"use client";
import * as T from "@radix-ui/react-tabs";
import { cn } from "@/lib/utils";

export const Tabs = T.Root;
export function TabsList({ className, ...p }: T.TabsListProps) {
  return <T.List className={cn("flex gap-1 overflow-x-auto border-b border-slate-200", className)} {...p} />;
}
export function TabsTrigger({ className, ...p }: T.TabsTriggerProps) {
  return (
    <T.Trigger
      className={cn("-mb-px whitespace-nowrap border-b-2 border-transparent px-3 py-2 text-sm text-slate-500 hover:text-slate-800 data-[state=active]:border-accent data-[state=active]:font-medium data-[state=active]:text-navy-900", className)}
      {...p}
    />
  );
}
export function TabsContent({ className, ...p }: T.TabsContentProps) {
  return <T.Content className={cn("fade-in pt-5 focus:outline-none", className)} {...p} />;
}
