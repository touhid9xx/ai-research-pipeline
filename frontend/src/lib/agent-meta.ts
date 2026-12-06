import { FileSearch, ScanText, ShieldCheck, Sparkles, type LucideIcon } from "lucide-react";

import type { AgentEventPayload } from "@/lib/api/schemas";

export type AgentRole = AgentEventPayload["agent_role"];

export interface AgentMeta {
  label: string;
  icon: LucideIcon;
}

/** Single source of truth for agent labels/icons (hero, event log, empty state). */
export const AGENT_META: Record<AgentRole, AgentMeta> = {
  search: { label: "Search", icon: FileSearch },
  extract: { label: "Extract", icon: ScanText },
  validate: { label: "Validate", icon: ShieldCheck },
  synthesize: { label: "Synthesize", icon: Sparkles },
};

/** Agent roles in pipeline order. */
export const AGENT_ROLES = Object.keys(AGENT_META) as AgentRole[];
