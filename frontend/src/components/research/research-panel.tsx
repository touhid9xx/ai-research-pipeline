"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Eye, EyeOff, FlaskConical, Loader2, RotateCcw, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { AgentEventLog, TaskRunBanner } from "@/components/research/agent-event-log";
import { EmptyReportState, ReportSkeleton } from "@/components/research/report-states";
import { TaskStatusCard } from "@/components/research/task-status-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api/client";
import type { ResearchStatusResponse } from "@/lib/api/schemas";
import { useAgentEvents } from "@/lib/api/use-agent-events";
import { researchKeys } from "@/lib/query-keys";
import { useUiStore } from "@/lib/stores/ui-store";
import { cn } from "@/lib/utils";

/** Mirrors the backend domain limit (B2 TopicHash, rule 17). */
export const MAX_TOPIC_LENGTH = 2000;

const STATUS_POLL_INTERVAL_MS = 2000;

/**
 * Research panel (F5 live wiring).
 *
 * Flow: submit (POST 202) → status query polls GET every 2s until the
 * task reaches a terminal state (completed/failed) → SSE EventSource
 * streams agent lifecycle events into the log while running. The status
 * card always reflects the polled projection; the run banner shows the
 * shimmering “Agent running…” state, the completion verdict, or the
 * failure verdict with retry. Polling/submit failures render styled
 * alerts with the backend request_id and explicit retry actions.
 */
export function ResearchPanel() {
  const topicDraft = useUiStore((s) => s.topicDraft);
  const setTopicDraft = useUiStore((s) => s.setTopicDraft);
  const [showSkeletonPreview, setShowSkeletonPreview] = useState(false);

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

  const { events, connectionState, reconnect } = useAgentEvents(taskId, taskId !== null && !isTerminal);

  const isTooLong = topicDraft.length > MAX_TOPIC_LENGTH;
  const hasDraft = topicDraft.trim().length > 0;
  // Empty topics stay clickable so the validation toast can fire (F4);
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
        toast.error("Submit failed", {
          description:
            error instanceof ApiError
              ? error.requestId
                ? `${error.message} (request_id: ${error.requestId})`
                : error.message
              : error instanceof Error
                ? error.message
                : undefined,
        });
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

  const reportBadge = showSkeletonPreview ? (
    <>
      <Loader2 className="size-3 animate-spin" aria-hidden="true" />
      Loading preview
    </>
  ) : submitMutation.isPending ? (
    "Submitting…"
  ) : statusQuery.isError ? (
    "Polling error"
  ) : task ? (
    task.status
  ) : (
    "Empty state"
  );

  return (
    <section id="research" aria-labelledby="research-heading" className="scroll-mt-24">
      <Card className="glass mx-auto max-w-3xl text-left shadow-xl">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle id="research-heading" className="flex items-center gap-2 text-lg">
              <FlaskConical className="size-5 text-primary" aria-hidden="true" />
              New research task
            </CardTitle>
            <Badge variant="outline">Live polling + SSE · F5</Badge>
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
              <div
                role="alert"
                className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm text-destructive"
              >
                <p>
                  Submit failed
                  {submitMutation.error instanceof ApiError
                    ? `: ${submitMutation.error.message}`
                    : submitMutation.error instanceof Error
                      ? `: ${submitMutation.error.message}`
                      : "."}
                  {submitMutation.error instanceof ApiError && submitMutation.error.requestId ? (
                    <span className="text-muted-foreground">
                      {" "}
                      (request_id: {submitMutation.error.requestId})
                    </span>
                  ) : null}
                </p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={submitMutation.isPending}
                  onClick={handleRetryResearch}
                >
                  <RotateCcw aria-hidden="true" />
                  Retry submit
                </Button>
              </div>
            )}

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-pressed={showSkeletonPreview}
                onClick={() => setShowSkeletonPreview((v) => !v)}
              >
                {showSkeletonPreview ? (
                  <EyeOff aria-hidden="true" />
                ) : (
                  <Eye aria-hidden="true" />
                )}
                {showSkeletonPreview ? "Hide skeleton preview" : "Preview skeleton"}
              </Button>

              <div className="flex items-center gap-3">
                <span className="hidden text-xs text-muted-foreground sm:inline">
                  Live API · B4/B5
                </span>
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
              {showSkeletonPreview ? (
                <motion.div
                  key="skeleton"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.25 }}
                >
                  <ReportSkeleton />
                </motion.div>
              ) : hasSubmitted ? (
                <motion.div
                  key="submitted"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.25 }}
                  className="space-y-4"
                >
                  {statusQuery.isError && (
                    <div
                      role="alert"
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-destructive/50 bg-destructive/10 p-4 text-sm text-destructive"
                    >
                      <p>
                        Status check failed
                        {statusQuery.error instanceof ApiError
                          ? `: ${statusQuery.error.message}`
                          : statusQuery.error instanceof Error
                            ? `: ${statusQuery.error.message}`
                            : "."}
                        {statusQuery.error instanceof ApiError && statusQuery.error.requestId ? (
                          <span className="text-muted-foreground">
                            {" "}
                            (request_id: {statusQuery.error.requestId})
                          </span>
                        ) : null}
                      </p>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => void statusQuery.refetch()}
                      >
                        <RotateCcw aria-hidden="true" />
                        Retry status check
                      </Button>
                    </div>
                  )}

                  <TaskStatusCard task={task} isSubmitting={submitMutation.isPending} />

                  {task && <TaskRunBanner task={task} onRetry={handleRetryResearch} />}

                  <AgentEventLog
                    events={events}
                    connectionState={connectionState}
                    hasTask={task !== undefined}
                    onReconnect={reconnect}
                  />
                </motion.div>
              ) : (
                <motion.div
                  key="empty"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.25 }}
                >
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
