"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Eye, EyeOff, FlaskConical, Loader2, Sparkles } from "lucide-react";
import { useState } from "react";

import { EmptyReportState, ReportSkeleton } from "@/components/research/report-states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useUiStore } from "@/lib/stores/ui-store";
import { cn } from "@/lib/utils";

/** Mirrors the backend domain limit (B2 TopicHash, rule 17) until the
 *  Pydantic/Zod boundary schemas land in B4/F3. */
export const MAX_TOPIC_LENGTH = 2000;

/**
 * FRONTEND-F2 static research shell.
 *
 * Glass topic card bound to the Zustand draft topic (hero sample chips set
 * it), live character counter + over-limit validation styling, a disabled
 * submit button (live wiring arrives in F4 — no API calls here), the empty
 * report state, and a skeleton-preview toggle for the loading layout.
 */
export function ResearchPanel() {
  const topicDraft = useUiStore((s) => s.topicDraft);
  const setTopicDraft = useUiStore((s) => s.setTopicDraft);
  const [showSkeletonPreview, setShowSkeletonPreview] = useState(false);

  const isTooLong = topicDraft.length > MAX_TOPIC_LENGTH;
  const hasDraft = topicDraft.trim().length > 0;

  return (
    <section id="research" aria-labelledby="research-heading" className="scroll-mt-24">
      <Card className="glass mx-auto max-w-3xl text-left shadow-xl">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle id="research-heading" className="flex items-center gap-2 text-lg">
              <FlaskConical className="size-5 text-primary" aria-hidden="true" />
              New research task
            </CardTitle>
            <Badge variant="outline">Static shell · F2</Badge>
          </div>
          <CardDescription>
            Describe what you want to know — names, timeframe and trade-offs
            sharpen the agents’ work. Live execution plugs in with the
            backend routes and lights up here in F4.
          </CardDescription>
        </CardHeader>

        <CardContent>
          <form onSubmit={(e) => e.preventDefault()}>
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
                      ? "Draft saved in UI state (Zustand). Live submit arrives in F4."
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
                  Submit goes live in F4
                </span>
                <Button
                  type="submit"
                  size="lg"
                  disabled
                  aria-disabled="true"
                  title="Live research wiring arrives in FRONTEND-F4"
                >
                  <Sparkles aria-hidden="true" />
                  Start research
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
                {showSkeletonPreview ? (
                  <>
                    <Loader2 className="size-3 animate-spin" aria-hidden="true" />
                    Loading preview
                  </>
                ) : (
                  "Empty state"
                )}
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
