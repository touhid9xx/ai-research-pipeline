"use client";

import { ErrorFallback } from "@/components/error-fallback";

/**
 * Route-segment error boundary (F6): catches render/data errors in the
 * app segment and offers reset/home recovery instead of a blank crash.
 */
export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return <ErrorFallback error={error} onReset={reset} />;
}
