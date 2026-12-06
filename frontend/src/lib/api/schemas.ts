import { z } from "zod";

/**
 * Zod boundary schemas (Frontend rule 34): every backend payload is parsed
 * here before it reaches components. Mirrors the backend Pydantic models.
 */

export const healthResponseSchema = z.object({
  status: z.literal("ok"),
});
export type HealthResponse = z.infer<typeof healthResponseSchema>;

export const readyResponseSchema = z.object({
  status: z.string(),
  checks: z.record(z.string(), z.boolean()),
});
export type ReadyResponse = z.infer<typeof readyResponseSchema>;

/**
 * Research task payloads (F3). Field names mirror the backend ResearchTask
 * serialization (snake_case); F4 parses the real POST/GET responses with
 * these same schemas — only the transport changes.
 */
export const researchStatusSchema = z.object({
  id: z.string().uuid(),
  topic_hash: z.string().length(64),
  topic_snippet: z.string(),
  status: z.enum(["pending", "running", "completed", "failed"]),
  report_schema: z.record(z.string(), z.unknown()).nullable(),
  model_version: z.string(),
  created_at: z.string(),
});
export type ResearchStatusResponse = z.infer<typeof researchStatusSchema>;

/** POST /api/v1/research (202) response body. */
export const submitResearchResponseSchema = z.object({
  task_id: z.string().uuid(),
});
export type SubmitResearchResponse = z.infer<typeof submitResearchResponseSchema>;

/** Backend uniform error envelope: { error: { code, message, request_id } }. */
export const apiErrorEnvelopeSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    request_id: z.string(),
  }),
});
export type ApiErrorEnvelope = z.infer<typeof apiErrorEnvelopeSchema>;
