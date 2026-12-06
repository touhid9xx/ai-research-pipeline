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

/** Backend uniform error envelope: { error: { code, message, request_id } }. */
export const apiErrorEnvelopeSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    request_id: z.string(),
  }),
});
export type ApiErrorEnvelope = z.infer<typeof apiErrorEnvelopeSchema>;
