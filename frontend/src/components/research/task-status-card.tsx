"use client";

import { ListOrdered, Loader2, ShieldCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ResearchStatusResponse } from "@/lib/api/schemas";
import { cn } from "@/lib/utils";

const STATUS_BADGE_VARIANT: Record<
  ResearchStatusResponse["status"],
  "warning" | "default" | "success" | "destructive"
> = {
  pending: "warning",
  running: "warning",
  completed: "success",
  failed: "destructive",
};

/**
 * Task status card (F3): submitting spinner while the (mock) mutation is
 * in flight, then the queued task's id/status/model from the Zod-parsed
 * response. F4 swaps the mock data source for GET /research/{task_id}
 * polling — this card's props stay the same.
 */
export function TaskStatusCard({
  task,
  isSubmitting,
}: {
  task: ResearchStatusResponse | undefined;
  isSubmitting: boolean;
}) {
  if (isSubmitting && !task) {
    return (
      <div
        className="flex items-center gap-3 rounded-xl border border-border bg-card/70 p-4 shadow-sm"
        role="status"
      >
        <Loader2 className="size-5 shrink-0 animate-spin text-warning" aria-hidden="true" />
        <div className="min-w-0 flex-1 space-y-2">
          <p className="text-sm font-medium">Submitting research task…</p>
          <Skeleton className="h-3 w-2/3" aria-hidden="true" />
        </div>
      </div>
    );
  }

  if (!task) {
    return null;
  }

  return (
    <div className="rounded-xl border border-border bg-card/70 p-4 shadow-sm" role="status">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-semibold">
          <ShieldCheck className="size-4 text-success" aria-hidden="true" />
          Task queued <span className="font-normal text-muted-foreground">(mock)</span>
        </p>
        <Badge variant={STATUS_BADGE_VARIANT[task.status]} className="gap-1.5">
          <span className="size-1.5 animate-pulse rounded-full bg-current" aria-hidden="true" />
          {task.status}
        </Badge>
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
        <dt className="text-muted-foreground">Task ID</dt>
        <dd className="break-all font-mono text-xs leading-relaxed">{task.id}</dd>
        <dt className="text-muted-foreground">Topic</dt>
        <dd className="truncate">{task.topic_snippet}</dd>
        <dt className="text-muted-foreground">Model</dt>
        <dd className="font-mono text-xs leading-relaxed">{task.model_version}</dd>
        <dt className="text-muted-foreground">Created</dt>
        <dd>{new Date(task.created_at).toLocaleString()}</dd>
      </dl>
    </div>
  );
}

const PLACEHOLDER_ROWS = ["w-3/4", "w-1/2", "w-2/3"] as const;

/**
 * Agent event log placeholder (F3): the live SSE stream lands in F5 on
 * GET /research/{task_id}/events. Until then this shows the layout with
 * muted placeholder rows (aria-live region ready for streamed events).
 */
export function EventLogPlaceholder({
  isSubmitting,
  hasTask,
}: {
  isSubmitting: boolean;
  hasTask: boolean;
}) {
  return (
    <div className="rounded-xl border border-border bg-card/70 p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="flex items-center gap-2 text-sm font-semibold">
          <ListOrdered className="size-4 text-primary" aria-hidden="true" />
          Agent events
        </h4>
        <Badge variant="outline">Live SSE in F5</Badge>
      </div>

      <p className="mt-3 flex items-center gap-2 text-sm text-muted-foreground" role="status">
        <span
          className={cn(
            "size-2 shrink-0 rounded-full",
            isSubmitting ? "animate-pulse bg-warning" : "bg-muted-foreground/40",
          )}
          aria-hidden="true"
        />
        {isSubmitting
          ? "Waiting for the first agent event…"
          : hasTask
            ? "Mock submission complete — live agent events will stream here via SSE."
            : "Events will appear here once a task is running."}
      </p>

      <ul className="mt-4 space-y-2.5" aria-hidden="true">
        {PLACEHOLDER_ROWS.map((width) => (
          <li key={width} className="flex items-center gap-2.5">
            <span className="size-2 shrink-0 rounded-full bg-muted" />
            <Skeleton className={cn("h-3", width)} />
          </li>
        ))}
      </ul>
      <div role="log" aria-live="polite" aria-label="Agent events" className="sr-only" />
    </div>
  );
}
