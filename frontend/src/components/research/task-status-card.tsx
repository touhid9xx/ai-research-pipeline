"use client";

import { Loader2, ShieldCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ResearchStatusResponse } from "@/lib/api/schemas";

const STATUS_TITLE: Record<ResearchStatusResponse["status"], string> = {
  pending: "Task queued",
  running: "Research running",
  completed: "Research complete",
  failed: "Research failed",
};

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
 * Task status card: submitting spinner while the mutation is in flight,
 * then the task's id/status/model from the Zod-parsed status response
 * (polled by the panel until terminal in F5).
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
          {STATUS_TITLE[task.status]}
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
