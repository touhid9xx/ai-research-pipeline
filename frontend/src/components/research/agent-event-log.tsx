"use client";

import { motion } from "framer-motion";
import {
  CircleAlert,
  FileSearch,
  Loader2,
  ListOrdered,
  RotateCcw,
  ScanText,
  ShieldCheck,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { AgentEventPayload, ResearchStatusResponse } from "@/lib/api/schemas";
import type { AgentEventConnectionState } from "@/lib/api/use-agent-events";
import { cn } from "@/lib/utils";

const ROLE_ICONS: Record<AgentEventPayload["agent_role"], LucideIcon> = {
  search: FileSearch,
  extract: ScanText,
  validate: ShieldCheck,
  synthesize: Sparkles,
};

const EVENT_TYPE_CLASS: Record<AgentEventPayload["event_type"], string> = {
  started: "bg-chart-2",
  progress: "bg-warning",
  tool_call: "bg-chart-1",
  step_completed: "bg-success",
  completed: "bg-success",
  failed: "bg-destructive",
};

/**
 * Run-state banner (F5): shimmering “Agent running…” while non-terminal,
 * a success verdict with report-section chips on completion, and a
 * failure verdict with retry on failure.
 */
export function TaskRunBanner({
  task,
  onRetry,
}: {
  task: ResearchStatusResponse;
  onRetry: () => void;
}) {
  if (task.status === "completed") {
    const sections = Array.isArray(task.report_schema?.sections)
      ? task.report_schema.sections.filter((s): s is string => typeof s === "string")
      : [];
    return (
      <div
        className="rounded-xl border border-success/50 bg-success/10 p-4 shadow-sm"
        role="status"
      >
        <p className="flex items-center gap-2 text-sm font-semibold">
          <ShieldCheck className="size-4 text-success" aria-hidden="true" />
          Research complete
        </p>
        {sections.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {sections.map((section) => (
              <Badge key={section} variant="secondary">
                {section}
              </Badge>
            ))}
          </div>
        )}
      </div>
    );
  }

  if (task.status === "failed") {
    return (
      <div
        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/50 bg-destructive/10 p-4 shadow-sm"
        role="alert"
      >
        <p className="flex items-center gap-2 text-sm font-semibold text-destructive">
          <CircleAlert className="size-4" aria-hidden="true" />
          Research failed — this task did not complete.
        </p>
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RotateCcw aria-hidden="true" />
          Retry research
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-xl border border-border bg-card/70 p-4 shadow-sm" role="status">
      <p className="flex items-center gap-2 text-sm font-semibold">
        <Loader2 className="size-4 animate-spin text-warning" aria-hidden="true" />
        Agent running…
      </p>
      <div aria-hidden="true" className="space-y-2">
        <Skeleton className="h-3 w-4/5" />
        <Skeleton className="h-3 w-3/5" />
        <Skeleton className="h-3 w-2/3" />
      </div>
    </div>
  );
}

const CONNECTION_BADGE: Record<
  AgentEventConnectionState,
  { label: string; variant: "success" | "warning" | "secondary" | "destructive" }
> = {
  idle: { label: "Idle", variant: "secondary" },
  connecting: { label: "Connecting…", variant: "warning" },
  open: { label: "Live", variant: "success" },
  closed: { label: "Disconnected", variant: "destructive" },
};

/**
 * Live agent-event log (F5): streamed AgentEvents newest-last with
 * connection state, manual reconnect, and auto-scroll. The surrounding
 * region is aria-live so screen readers announce streamed steps.
 */
export function AgentEventLog({
  events,
  connectionState,
  hasTask,
  onReconnect,
}: {
  events: AgentEventPayload[];
  connectionState: AgentEventConnectionState;
  hasTask: boolean;
  onReconnect: () => void;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const badge = CONNECTION_BADGE[connectionState];

  useEffect(() => {
    const el = scrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [events.length]);

  return (
    <div className="rounded-xl border border-border bg-card/70 p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="flex items-center gap-2 text-sm font-semibold">
          <ListOrdered className="size-4 text-primary" aria-hidden="true" />
          Agent events
        </h4>
        <div className="flex items-center gap-2">
          <Badge variant={badge.variant} className="gap-1.5">
            <span
              className={cn(
                "size-1.5 rounded-full bg-current",
                connectionState === "connecting" || connectionState === "open" ? "animate-pulse" : "",
              )}
              aria-hidden="true"
            />
            {badge.label}
          </Badge>
          {connectionState === "closed" && (
            <Button variant="ghost" size="sm" onClick={onReconnect}>
              <RotateCcw aria-hidden="true" />
              Reconnect
            </Button>
          )}
        </div>
      </div>

      {events.length === 0 ? (
        <p className="mt-3 flex items-center gap-2 text-sm text-muted-foreground" role="status">
          <span
            className={cn(
              "size-2 shrink-0 rounded-full",
              hasTask ? "animate-pulse bg-warning" : "bg-muted-foreground/40",
            )}
            aria-hidden="true"
          />
          {hasTask
            ? "Waiting for the first agent event…"
            : "Events will appear here once a task is running."}
        </p>
      ) : (
        <div
          ref={scrollRef}
          className="mt-3 max-h-80 space-y-1.5 overflow-y-auto pr-1"
          role="log"
          aria-live="polite"
          aria-label="Agent events"
        >
          {events.map((event) => {
            const Icon = ROLE_ICONS[event.agent_role];
            return (
              <motion.div
                key={event.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.2 }}
                className="flex items-center gap-2.5 rounded-lg border border-border/60 bg-background/50 px-3 py-2"
              >
                <span
                  className={cn("size-2 shrink-0 rounded-full", EVENT_TYPE_CLASS[event.event_type])}
                  aria-hidden="true"
                />
                <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span className="shrink-0 text-sm font-medium">{event.agent_role}</span>
                <span className="min-w-0 truncate font-mono text-xs text-muted-foreground">
                  {event.event_type}
                </span>
                <time className="ml-auto shrink-0 text-xs tabular-nums text-muted-foreground">
                  {new Date(event.emitted_at).toLocaleTimeString()}
                </time>
              </motion.div>
            );
          })}
        </div>
      )}
    </div>
  );
}
