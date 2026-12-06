import { FileSearch, ScanText, ShieldCheck, Sparkles, type LucideIcon } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";

const AGENT_CHIPS: { role: string; icon: LucideIcon }[] = [
  { role: "Search", icon: FileSearch },
  { role: "Extract", icon: ScanText },
  { role: "Validate", icon: ShieldCheck },
  { role: "Synthesize", icon: Sparkles },
];

/**
 * F2 static report states (no API wiring yet):
 * - EmptyReportState: shown before any research runs (rule 35: empty).
 * - ReportSkeleton: shimmer layout shown while agents stream (toggled by
 *   the preview button in F2; driven by real loading state from F5).
 */
export function EmptyReportState() {
  return (
    <div className="rounded-xl border border-dashed border-border bg-muted/30 px-6 py-12 text-center">
      <div className="mx-auto grid size-12 place-items-center rounded-full bg-secondary shadow-inner">
        <FileSearch className="size-6 text-muted-foreground" aria-hidden="true" />
      </div>
      <h4 className="mt-4 font-semibold">No research yet</h4>
      <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-muted-foreground">
        Your streaming report will appear here — section by section, with live
        agent status. For now, preview the loading layout with the skeleton
        toggle above.
      </p>
      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        {AGENT_CHIPS.map((agent) => (
          <span
            key={agent.role}
            className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card/70 px-2.5 py-1 text-xs text-muted-foreground"
          >
            <agent.icon className="size-3.5" aria-hidden="true" />
            {agent.role}
          </span>
        ))}
      </div>
    </div>
  );
}

export function ReportSkeleton() {
  return (
    <div className="space-y-5" role="status" aria-label="Loading report preview">
      <span className="sr-only">Loading…</span>
      <div aria-hidden="true" className="space-y-3">
        <Skeleton className="h-7 w-1/2" />
        <Skeleton className="h-4 w-3/4" />
        <Skeleton className="h-4 w-2/3" />
      </div>
      <div aria-hidden="true" className="grid gap-3 sm:grid-cols-3">
        {["a", "b", "c"].map((k) => (
          <Skeleton key={k} className="h-24 rounded-xl" />
        ))}
      </div>
      <Skeleton aria-hidden="true" className="h-44 w-full rounded-xl" />
      <div aria-hidden="true" className="space-y-3">
        <Skeleton className="h-5 w-1/3" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-5/6" />
        <Skeleton className="h-4 w-4/6" />
      </div>
    </div>
  );
}
