"use client";

import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  FileSearch,
  HeartPulse,
  Loader2,
  PencilLine,
  ScanText,
  ShieldCheck,
  Sparkles,
  X,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { api, ApiError, getApiBaseUrl } from "@/lib/api/client";
import { healthKeys } from "@/lib/query-keys";
import { useUiStore } from "@/lib/stores/ui-store";
import { cn } from "@/lib/utils";

const SAMPLE_TOPICS = [
  "Quantum error correction advances",
  "Solid-state battery recycling economics",
  "Transformer inference cost trends",
] as const;

interface AgentPreview {
  role: string;
  blurb: string;
  icon: LucideIcon;
  iconClass: string;
}

const AGENTS: AgentPreview[] = [
  {
    role: "Search",
    blurb: "Fans out queries and gathers candidate sources in parallel.",
    icon: FileSearch,
    iconClass: "text-chart-2",
  },
  {
    role: "Extract",
    blurb: "Pulls structured evidence out of raw pages and papers.",
    icon: ScanText,
    iconClass: "text-chart-3",
  },
  {
    role: "Validate",
    blurb: "Scores credibility, cross-checks claims, flags weak evidence.",
    icon: ShieldCheck,
    iconClass: "text-success",
  },
  {
    role: "Synthesize",
    blurb: "Composes the cited, structured report you read at the end.",
    icon: Sparkles,
    iconClass: "text-chart-1",
  },
];

/**
 * F1 hero: vibrant gradient headline, glass backend-status card wired to
 * the real B1 API through TanStack Query + the typed client, sample-topic
 * chips driving the Zustand UI store, and the four agent preview cards.
 * The research form itself arrives in F2.
 */
export function Hero() {
  const [healthRequested, setHealthRequested] = useState(false);
  const topicDraft = useUiStore((s) => s.topicDraft);
  const setTopicDraft = useUiStore((s) => s.setTopicDraft);
  const clearTopicDraft = useUiStore((s) => s.clearTopicDraft);

  const health = useQuery({
    queryKey: healthKeys.status(),
    queryFn: ({ signal }) => api.healthz(signal),
    enabled: healthRequested,
  });

  const apiError = health.error instanceof ApiError ? health.error : null;

  async function pingApi(): Promise<void> {
    setHealthRequested(true);
    const result = await health.refetch();
    if (result.data) {
      toast.success("API reachable", {
        description: `/healthz responded "${result.data.status}"`,
      });
    } else if (result.error instanceof ApiError) {
      toast.error("API unreachable", {
        description: result.error.requestId
          ? `${result.error.message} (request_id: ${result.error.requestId})`
          : result.error.message,
      });
    } else {
      toast.error("API unreachable", { description: "The health check failed." });
    }
  }

  const statusDotClass = health.isFetching
    ? "animate-pulse bg-warning"
    : health.data
      ? "bg-success"
      : health.error
        ? "bg-destructive"
        : "bg-muted-foreground/40";

  const statusLabel = health.isFetching
    ? "Pinging the API…"
    : health.data
      ? `Connected — /healthz says "${health.data.status}"`
      : health.error
        ? "Not connected yet"
        : "Not checked yet";

  return (
    <section className="mx-auto w-full max-w-6xl px-4 pb-20 pt-14 text-center sm:px-6 sm:pt-20">
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease: "easeOut" }}
      >
        <Badge variant="outline" className="glass px-3 py-1 text-xs">
          <Sparkles className="size-3.5 text-primary" aria-hidden="true" />
          Multi-agent autonomous research
        </Badge>

        <h1 className="mx-auto mt-6 max-w-3xl text-5xl font-extrabold leading-[1.05] tracking-tight sm:text-6xl lg:text-7xl">
          Research at
          <br />
          <span className="text-gradient">machine speed.</span>
        </h1>

        <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-muted-foreground">
          Submit a topic and four specialised agents — Search, Extract,
          Validate, Synthesize — stream a cited, structured report straight
          into this page.
        </p>

        <div className="mt-8 flex flex-col flex-wrap items-center justify-center gap-3">
          <Button size="lg" disabled aria-disabled="true" title="Research runs from stage F2">
            <Sparkles aria-hidden="true" />
            Start researching
          </Button>
          <Button size="lg" variant="outline" asChild>
            <a href="#api-status">
              <HeartPulse aria-hidden="true" />
              Check API status
            </a>
          </Button>
        </div>
        <p className="mt-3 text-sm text-muted-foreground">
          The research form plugs in next stage — the API plumbing is live now.
        </p>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, delay: 0.12, ease: "easeOut" }}
        className="mt-10"
      >
        <p className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Try a sample prompt
        </p>
        <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
          {SAMPLE_TOPICS.map((topic) => (
            <button
              key={topic}
              type="button"
              onClick={() => {
                setTopicDraft(topic);
                toast.info("Draft saved to UI state", { description: topic });
              }}
              className={cn(
                "rounded-full border border-border bg-card/70 px-3.5 py-1.5 text-sm shadow-sm backdrop-blur",
                "transition-all duration-200 hover:-translate-y-px hover:border-primary/50 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              )}
            >
              {topic}
            </button>
          ))}
        </div>

        <AnimatePresence>
          {topicDraft && (
            <motion.div
              key="draft"
              initial={{ opacity: 0, y: 8, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8, scale: 0.98 }}
              transition={{ duration: 0.25 }}
              className="glass mx-auto mt-4 flex max-w-xl items-center gap-2 rounded-full py-2 pl-4 pr-2 text-left"
              role="status"
            >
              <PencilLine className="size-4 shrink-0 text-primary" aria-hidden="true" />
              <span className="min-w-0 flex-1 truncate text-sm">
                Draft: <span className="font-medium">{topicDraft}</span>
              </span>
              <Button
                variant="ghost"
                size="icon"
                className="size-7 shrink-0"
                aria-label="Clear draft topic"
                title="Clear draft topic"
                onClick={clearTopicDraft}
              >
                <X aria-hidden="true" />
              </Button>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>

      <motion.div
        id="api-status"
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, delay: 0.22, ease: "easeOut" }}
        className="scroll-mt-24"
      >
        <Card className="glass mx-auto mt-10 max-w-xl text-left shadow-xl transition-transform duration-300 hover:-translate-y-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <HeartPulse className="size-5 text-primary" aria-hidden="true" />
              Backend status
            </CardTitle>
            <CardDescription className="break-all font-mono text-xs">
              {getApiBaseUrl()}/healthz — typed client + TanStack Query
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="flex items-center gap-2 text-sm" role="status">
                <span className={cn("size-2.5 rounded-full", statusDotClass)} aria-hidden="true" />
                {statusLabel}
              </p>
              <Button onClick={pingApi} disabled={health.isFetching}>
                {health.isFetching ? (
                  <Loader2 className="animate-spin" aria-hidden="true" />
                ) : (
                  <HeartPulse aria-hidden="true" />
                )}
                {health.isFetching ? "Pinging…" : "Ping API"}
              </Button>
            </div>
            {apiError && (
              <p className="mt-3 text-sm text-destructive">
                {apiError.message}
                {apiError.requestId ? (
                  <span className="text-muted-foreground"> (request_id: {apiError.requestId})</span>
                ) : null}
              </p>
            )}
          </CardContent>
        </Card>
      </motion.div>

      <div className="mt-16 grid gap-4 text-left sm:grid-cols-2 lg:grid-cols-4">
        {AGENTS.map((agent, index) => (
          <motion.div
            key={agent.role}
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.3 + index * 0.09, ease: "easeOut" }}
            whileHover={{ y: -4 }}
          >
            <Card className="glass h-full transition-shadow duration-300 hover:shadow-lg">
              <CardHeader>
                <div className="mb-2 grid size-10 place-items-center rounded-xl bg-secondary shadow-inner">
                  <agent.icon className={cn("size-5", agent.iconClass)} aria-hidden="true" />
                </div>
                <CardTitle>{agent.role}</CardTitle>
                <CardDescription>{agent.blurb}</CardDescription>
              </CardHeader>
            </Card>
          </motion.div>
        ))}
      </div>
    </section>
  );
}
