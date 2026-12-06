"use client";

import { motion } from "framer-motion";
import { HeartPulse, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { ApiStatusCard } from "@/components/api-status-card";
import { ResearchPanel } from "@/components/research/research-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { AGENT_META, type AgentRole } from "@/lib/agent-meta";
import { useUiStore } from "@/lib/stores/ui-store";
import { cn } from "@/lib/utils";

const SAMPLE_TOPICS = [
  "Quantum error correction advances",
  "Solid-state battery recycling economics",
  "Transformer inference cost trends",
] as const;

const AGENTS: { role: AgentRole; blurb: string; iconClass: string }[] = [
  {
    role: "search",
    blurb: "Fans out queries and gathers candidate sources in parallel.",
    iconClass: "text-chart-2",
  },
  {
    role: "extract",
    blurb: "Pulls structured evidence out of raw pages and papers.",
    iconClass: "text-chart-3",
  },
  {
    role: "validate",
    blurb: "Scores credibility, cross-checks claims, flags weak evidence.",
    iconClass: "text-success",
  },
  {
    role: "synthesize",
    blurb: "Produces the final structured report schema for the task.",
    iconClass: "text-chart-1",
  },
];

/** Fade-up entrance wrapper; respects reduced-motion via MotionConfig. */
function Reveal({
  delay = 0,
  className,
  children,
}: {
  delay?: number;
  className?: string;
  children: ReactNode;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.55, delay, ease: "easeOut" }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export function Hero() {
  const setTopicDraft = useUiStore((s) => s.setTopicDraft);

  return (
    <section className="mx-auto w-full max-w-6xl px-4 pb-20 pt-14 text-center sm:px-6 sm:pt-20">
      <Reveal>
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
          Validate, Synthesize — run in sequence while you watch their
          progress stream in live.
        </p>

        <div className="mt-8 flex flex-col flex-wrap items-center justify-center gap-3">
          <Button size="lg" asChild>
            <a href="#research">
              <Sparkles aria-hidden="true" />
              Start researching
            </a>
          </Button>
          <Button size="lg" variant="outline" asChild>
            <a href="#api-status">
              <HeartPulse aria-hidden="true" />
              Check API status
            </a>
          </Button>
        </div>
      </Reveal>

      <Reveal delay={0.12} className="mt-10">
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
                toast.info("Draft loaded into the research panel", { description: topic });
                document.getElementById("research-topic")?.focus();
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
      </Reveal>

      <Reveal delay={0.18} className="mt-10">
        <ResearchPanel />
      </Reveal>

      <Reveal delay={0.22} className="scroll-mt-24">
        <div id="api-status" className="mt-10">
          <ApiStatusCard />
        </div>
      </Reveal>

      <div className="mt-16 grid gap-4 text-left sm:grid-cols-2 lg:grid-cols-4">
        {AGENTS.map((agent, index) => {
          const meta = AGENT_META[agent.role];
          const Icon = meta.icon;
          return (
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
                    <Icon className={cn("size-5", agent.iconClass)} aria-hidden="true" />
                  </div>
                  <CardTitle>{meta.label}</CardTitle>
                  <CardDescription>{agent.blurb}</CardDescription>
                </CardHeader>
              </Card>
            </motion.div>
          );
        })}
      </div>
    </section>
  );
}
