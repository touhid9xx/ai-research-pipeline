"use client";

import { useEffect, useRef, useState } from "react";

import { getApiBaseUrl } from "@/lib/api/client";
import { AGENT_EVENT_TYPES, agentEventSchema, type AgentEventPayload } from "@/lib/api/schemas";

export type AgentEventConnectionState = "idle" | "connecting" | "open" | "closed";

/**
 * Live agent-event stream: opens an EventSource on
 * GET /api/v1/research/{task_id}/events, Zod-parses each frame, dedupes
 * by event id (reconnect replays are expected), and exposes connection
 * state + manual reconnect. Browser EventSource auto-reconnects while
 * CONNECTING; readyState CLOSED surfaces as an error the UI can retry.
 * Heartbeat comments from the backend are ignored by EventSource itself.
 */
export function useAgentEvents(taskId: string | null, enabled: boolean) {
  const [events, setEvents] = useState<AgentEventPayload[]>([]);
  const [connectionState, setConnectionState] =
    useState<AgentEventConnectionState>("idle");
  const [attempt, setAttempt] = useState(0);
  const seenIds = useRef<Set<string>>(new Set());

  // Reset the log when a new task is submitted (events are per-task).
  const [trackedTaskId, setTrackedTaskId] = useState(taskId);
  if (taskId !== trackedTaskId) {
    setTrackedTaskId(taskId);
    setEvents([]);
    seenIds.current.clear();
  }

  useEffect(() => {
    if (!taskId || !enabled) {
      setConnectionState("idle");
      return;
    }

    setConnectionState("connecting");
    const url = `${getApiBaseUrl()}/api/v1/research/${encodeURIComponent(taskId)}/events`;
    const source = new EventSource(url);

    source.onopen = () => {
      setConnectionState("open");
    };
    source.onerror = () => {
      setConnectionState(source.readyState === EventSource.CLOSED ? "closed" : "connecting");
    };

    for (const eventType of AGENT_EVENT_TYPES) {
      source.addEventListener(eventType, (event) => {
        let raw: unknown;
        try {
          raw = JSON.parse((event as MessageEvent<string>).data) as unknown;
        } catch {
          return;
        }
        const parsed = agentEventSchema.safeParse(raw);
        if (!parsed.success || seenIds.current.has(parsed.data.id)) {
          return;
        }
        seenIds.current.add(parsed.data.id);
        setEvents((prev) => [...prev, parsed.data]);
      });
    }

    return () => {
      source.close();
    };
  }, [taskId, enabled, attempt]);

  function reconnect(): void {
    setAttempt((n) => n + 1);
  }

  return { events, connectionState, reconnect };
}
