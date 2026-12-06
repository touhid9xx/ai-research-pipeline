import {
  researchStatusSchema,
  submitResearchResponseSchema,
  type ResearchStatusResponse,
  type SubmitResearchResponse,
} from "@/lib/api/schemas";

/**
 * MOCK research transport (FRONTEND-F3 only).
 *
 * Simulates the B4 backend contract offline: a short async delay, then a
 * fake pending task parsed through the same Zod schemas the real client
 * will use in F4. Replace these two functions with `api` calls in
 * lib/api/client.ts at F4 — components and schemas stay unchanged.
 */

export const MOCK_SUBMIT_DELAY_MS = 900;

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function fakeTopicHash(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function submitResearchMock(
  topic: string,
  signal?: AbortSignal,
): Promise<SubmitResearchResponse> {
  await delay(MOCK_SUBMIT_DELAY_MS, signal);
  return submitResearchResponseSchema.parse({ task_id: crypto.randomUUID() });
}

export async function fetchResearchStatusMock(
  taskId: string,
  topic: string,
  signal?: AbortSignal,
): Promise<ResearchStatusResponse> {
  await delay(MOCK_SUBMIT_DELAY_MS, signal);
  return researchStatusSchema.parse({
    id: taskId,
    topic_hash: fakeTopicHash(),
    topic_snippet: topic.trim().replace(/\s+/g, " ").slice(0, 140),
    status: "pending",
    report_schema: null,
    model_version: "stub-0.1.0",
    created_at: new Date().toISOString(),
  });
}
