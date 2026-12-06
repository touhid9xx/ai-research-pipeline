"use client";

import { ErrorFallback } from "@/components/error-fallback";

import "./globals.css";

/**
 * Root-layout error boundary (F6): last-resort fallback when even the
 * root layout fails. Must render its own <html>/<body> because it
 * replaces the root layout entirely.
 */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">
        <ErrorFallback error={error} onReset={reset} />
      </body>
    </html>
  );
}
