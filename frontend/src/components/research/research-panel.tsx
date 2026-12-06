"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { FlaskConical, Loader2, RotateCcw, Sparkles } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { AgentEventLog, TaskRunBanner } from "@/components/research/agent-event-log";
import { EmptyReportState } from "@/components/research/report-states";
import { TaskStatusCard } from "@/components/research/task-status-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError, formatApiError } from "@/lib/api/client";
import type { ResearchStatusResponse } from "@/lib/api/schemas";
import { useAgentEvents } from "@/lib/api/use-agent-events";
import { researchKeys } from "@/lib/query-keys";
import { useUiStore } from "@/lib/stores/ui-store";
import { cn } from "@/lib/utils";

/** Mirrors the backend domain limit for topic length. */
export const MAX_TOPIC_LENGTH = 2000;

const STATUS_POLL_INTERVAL_MS = 2000;

/** Shared enter/exit animation for the report-area panes below. */
const paneMotion = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -8 },
  transition: { duration: 0.25 },
} as const;

/**
 * Research panel: submit (POST 202) → status query polls GET every 2s
 * until the task reaches a terminal state (completed/failed) → SSE
 * EventSource streams agent lifecycle events into the log while running.
 * Failures render styled alerts with the backend request_id and a retry.
 */
export function ResearchPanel() {
  const topicDraft = useUiStore((s) => s.topicDraft);
  const setTopicDraft = useUiStore((s) => s.setTopicDraft);
  const submitMutation = useMutation({
    mutationFn: async (topic: string): Promise<ResearchStatusResponse> => {
      const { task_id } = await api.submitResearch(topic);
      return api.getResearchStatus(task_id);
    },
    retry: false,
  });

  const taskId = submitMutation.data?.id ?? null;
  const statusQuery = useQuery({
    queryKey: researchKeys.status(taskId ?? "none"),
    queryFn: ({ signal }) => {
      if (!taskId) {
        throw new Error("No task to poll");
      }
      return api.getResearchStatus(taskId, signal);
    },
    enabled: taskId !== null,
    initialData: submitMutation.data,
    staleTime: 0,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "completed" || status === "failed" ? false : STATUS_POLL_INTERVAL_MS;
    },
  });

  const task = statusQuery.data ?? submitMutation.data;
  const isTerminal = task?.status === "completed" || task?.status === "failed";

  // Keep SSE enabled until the terminal *event* arrives — not merely
  // until polling sees a terminal status. Workers finish in ~0.2s, so
  // gating on isTerminal connected the stream too late (or never) and
  // the log stayed "Waiting…" under a completed verdict. The backend
  // replays unconsumed events from the group offset once connected.
  const [streamDone, setStreamDone] = useState(false);
  const { events, connectionState, reconnect } = useAgentEvents(
    taskId,
    taskId !== null && !streamDone,
  );
  useEffect(() => {
    setStreamDone(false);
  }, [taskId]);
  useEffect(() => {
    if (events.some((e) => e.event_type === "completed" || e.event_type === "failed")) {
      setStreamDone(true);
    }
  }, [events]);

  const isTooLong = topicDraft.length > MAX_TOPIC_LENGTH;
  const hasDraft = topicDraft.trim().length > 0;
  // Empty topics stay clickable so the validation toast can fire;
  // over-limit and in-flight states disable the button.
  const canSubmit = !isTooLong && !submitMutation.isPending;
  const hasSubmitted = submitMutation.isPending || task !== undefined;

  function submitTopic(topic: string): void {
    submitMutation.mutate(topic, {
      onSuccess: (submitted) => {
        toast.success("Research task queued", {
          description: `task_id ${submitted.id}`,
        });
      },
      onError: (error) => {
        toast.error("Submit failed", { description: formatApiError(error) });
      },
    });
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>): void {
    e.preventDefault();
    const topic = topicDraft.trim();
    if (isTooLong || submitMutation.isPending) {
      return;
    }
    if (!topic) {
      toast.error("Enter a research topic first", {
        description: "The topic is required (1–2000 characters).",
      });
      document.getElementById("research-topic")?.focus();
      return;
    }
    submitTopic(topic);
  }

  function handleRetryResearch(): void {
    const topic = submitMutation.variables ?? topicDraft.trim();
    if (topic) {
      submitTopic(topic);
    }
  }

  const reportBadge = submitMutation.isPending
    ? "Submitting…"
    : statusQuery.isError
      ? "Polling error"
      : task
        ? task.status
        : "Empty state";

  return (
    <section id="research" aria-labelledby="research-heading" className="scroll-mt-24">
      <Card className="glass mx-auto max-w-3xl text-left shadow-xl">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle id="research-heading" className="flex items-center gap-2 text-lg">
              <FlaskConical className="size-5 text-primary" aria-hidden="true" />
              New research task
            </CardTitle>
            <Badge variant="outline">Live status + events</Badge>
          </div>
          <CardDescription>
            Describe what you want to know — names, timeframe and trade-offs
            sharpen the agents’ work. Status polls until terminal while
            agent events stream in live below.
          </CardDescription>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit}>
            <div className="space-y-2">
              <Label htmlFor="research-topic">Research topic</Label>
              <Textarea
                id="research-topic"
                value={topicDraft}
                onChange={(e) => setTopicDraft(e.target.value)}
                rows={4}
                placeholder="e.g. What are the leading approaches to solid-state battery recycling, and what are the trade-offs?"
                aria-describedby="research-topic-hint research-topic-count"
                aria-invalid={isTooLong}
                className="min-h-28 resize-y bg-background/60 focus-visible:ring-primary/50"
              />
              <div className="flex items-start justify-between gap-4 text-xs">
                <p
                  id="research-topic-hint"
                  role={isTooLong ? "alert" : undefined}
                  className={isTooLong ? "font-medium text-destructive" : "text-muted-foreground"}
                >
                  {isTooLong
                    ? `Topic is ${topicDraft.length - MAX_TOPIC_LENGTH} characters over the ${MAX_TOPIC_LENGTH} limit.`
                    : hasDraft
                      ? "Ready — submits live; status polls and agent events stream below."
                      : "Be specific — the agents work better with a sharp question."}
                </p>
                <p
                  id="research-topic-count"
                  className={cn(
                    "shrink-0 tabular-nums",
                    isTooLong ? "font-semibold text-destructive" : "text-muted-foreground",
                  )}
                >
                  {topicDraft.length} / {MAX_TOPIC_LENGTH}
                </p>
              </div>
            </div>

            {submitMutation.isError && (
              <ErrorAlert
                title="Submit failed"
                error={submitMutation.error}
                onRetry={handleRetryResearch}
                retryLabel="Retry submit"
                retryDisabled={submitMutation.isPending}
              />
            )}

            <div className="mt-4 flex items-center justify-end">
              <div className="flex items-center gap-3">
                <Button
                  type="submit"
                  size="lg"
                  disabled={!canSubmit}
                  title={
                    submitMutation.isPending
                      ? "Submitting research task…"
                      : !hasDraft
                        ? "Enter a research topic first"
                        : isTooLong
                          ? "Topic exceeds the 2000 character limit"
                          : "Submit research task"
                  }
                >
                  {submitMutation.isPending ? (
                    <Loader2 className="animate-spin" aria-hidden="true" />
                  ) : (
                    <Sparkles aria-hidden="true" />
                  )}
                  {submitMutation.isPending ? "Submitting…" : "Start research"}
                </Button>
              </div>
            </div>
          </form>

          <div className="mt-6 border-t pt-6">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold uppercase tracking-widest text-muted-foreground">
                Report
              </h3>
              <Badge variant="secondary" className="gap-1.5">
                {reportBadge}
              </Badge>
            </div>

            <AnimatePresence mode="wait" initial={false}>
              {hasSubmitted ? (
                <motion.div key="submitted" {...paneMotion} className="space-y-4">
                  {statusQuery.isError && (
                    <ErrorAlert
                      title="Status check failed"
                      error={statusQuery.error}
                      onRetry={() => void statusQuery.refetch()}
                      retryLabel="Retry status check"
                      boxed
                    />
                  )}

                  <TaskStatusCard task={task} isSubmitting={submitMutation.isPending} />

                  {task && <TaskRunBanner task={task} onRetry={handleRetryResearch} />}

                  <AgentEventLog
                    events={events}
                    connectionState={connectionState}
                    hasTask={task !== undefined}
                    isTerminal={isTerminal}
                    onReconnect={reconnect}
                  />
                </motion.div>
              ) : (
                <motion.div key="empty" {...paneMotion}>
                  <EmptyReportState />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </CardContent>
      </Card>
    </section>
  );
}

/** Inline/boxed error row: message + request_id plus an optional retry action. */
function ErrorAlert({
  title,
  error,
  onRetry,
  retryLabel,
  retryDisabled = false,
  boxed = false,
}: {
  title: string;
  error: unknown;
  onRetry: () => void;
  retryLabel: string;
  retryDisabled?: boolean;
  boxed?: boolean;
}) {
  const message =
    error instanceof ApiError || error instanceof Error ? error.message : null;
  const requestId = error instanceof ApiError ? error.requestId : null;

  return (
    <div
      role="alert"
      className={
        boxed
          ? "flex flex-wrap items-center justify-between gap-2 rounded-xl border border-destructive/50 bg-destructive/10 p-4 text-sm text-destructive"
          : "mt-3 flex flex-wrap items-center justify-between gap-2 text-sm text-destructive"
      }
    >
      <p>
        {title}
        {message ? `: ${message}` : "."}
        {requestId ? (
          <span className="text-muted-foreground"> (request_id: {requestId})</span>
        ) : null}
      </p>
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={retryDisabled}
        onClick={onRetry}
      >
        <RotateCcw aria-hidden="true" />
        {retryLabel}
      </Button>
    </div>
  );
}
