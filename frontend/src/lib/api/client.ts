import type { z } from "zod";

import {
  apiErrorEnvelopeSchema,
  healthResponseSchema,
  readyResponseSchema,
  researchStatusSchema,
  submitResearchResponseSchema,
  type HealthResponse,
  type ReadyResponse,
  type ResearchStatusResponse,
  type SubmitResearchResponse,
} from "@/lib/api/schemas";

/**
 * Typed API client (Frontend rule 33).
 *
 * - Base URL from NEXT_PUBLIC_API_BASE_URL (never hardcoded per-call).
 * - Every response is Zod-parsed at the boundary.
 * - Failures are normalized to ApiError carrying the backend error code and
 *   request_id, so UI toasts/states can show them (rule 35).
 * Research endpoints (F4) ride the same request() helper; the SSE helper
 * lands with the event stream in F5.
 */

export function getApiBaseUrl(): string {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
  return base.endsWith("/") ? base.slice(0, -1) : base;
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly requestId: string | null;

  constructor(code: string, message: string, status: number, requestId: string | null) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.requestId = requestId;
  }
}

async function request<T>(
  path: string,
  schema: z.ZodType<T>,
  init?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(
      "network_error",
      "Could not reach the API. Is the backend running?",
      0,
      null,
    );
  }

  const body: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    const envelope = apiErrorEnvelopeSchema.safeParse(body);
    if (envelope.success) {
      const { code, message, request_id } = envelope.data.error;
      throw new ApiError(code, message, response.status, request_id);
    }
    throw new ApiError("http_error", `Request failed (${response.status})`, response.status, null);
  }

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    throw new ApiError(
      "invalid_response",
      "The API returned a response that did not match the expected schema.",
      response.status,
      null,
    );
  }
  return parsed.data;
}

export const api = {
  healthz(signal?: AbortSignal): Promise<HealthResponse> {
    return request("/healthz", healthResponseSchema, { signal });
  },
  readyz(signal?: AbortSignal): Promise<ReadyResponse> {
    return request("/readyz", readyResponseSchema, { signal });
  },
  /** POST /api/v1/research -> 202 { task_id } (raw topic sent once, over TLS/localhost only in dev). */
  submitResearch(topic: string, signal?: AbortSignal): Promise<SubmitResearchResponse> {
    return request("/api/v1/research", submitResearchResponseSchema, {
      method: "POST",
      body: JSON.stringify({ topic }),
      signal,
    });
  },
  /** GET /api/v1/research/{task_id} -> task status projection. */
  getResearchStatus(
    taskId: string,
    signal?: AbortSignal,
  ): Promise<ResearchStatusResponse> {
    return request(`/api/v1/research/${encodeURIComponent(taskId)}`, researchStatusSchema, {
      signal,
    });
  },
};
