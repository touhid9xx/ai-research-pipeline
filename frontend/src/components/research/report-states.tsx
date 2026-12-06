import { FileSearch } from "lucide-react";

import { AGENT_META, AGENT_ROLES } from "@/lib/agent-meta";

/** Empty state shown before any research task is submitted. */
export function EmptyReportState() {
  return (
    <div className="rounded-xl border border-dashed border-border bg-muted/30 px-6 py-12 text-center">
      <div className="mx-auto grid size-12 place-items-center rounded-full bg-secondary shadow-inner">
        <FileSearch className="size-6 text-muted-foreground" aria-hidden="true" />
      </div>
      <h4 className="mt-4 font-semibold">No research yet</h4>
      <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-muted-foreground">
        Submit a topic above and the agents&apos; progress — then the final
        task status — will appear here.
      </p>
      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        {AGENT_ROLES.map((role) => {
          const Icon = AGENT_META[role].icon;
          return (
            <span
              key={role}
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card/70 px-2.5 py-1 text-xs text-muted-foreground"
            >
              <Icon className="size-3.5" aria-hidden="true" />
              {AGENT_META[role].label}
            </span>
          );
        })}
      </div>
    </div>
  );
}
