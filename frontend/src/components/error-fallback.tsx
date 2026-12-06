"use client";

import { CircleAlert, Home, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";

/**
 * Shared error-boundary fallback (F6): used by app/error.tsx (route
 * segment) and app/global-error.tsx (root layout). Deliberately renders
 * error.message/digest for diagnosability without any stack trace, and
 * offers reset (re-render the segment) or a hard navigation home.
 */
export function ErrorFallback({
  error,
  onReset,
}: {
  error: Error & { digest?: string };
  onReset: () => void;
}) {
  return (
    <main className="grid min-h-[50vh] place-items-center px-4 py-16">
      <div
        role="alert"
        className="glass w-full max-w-md rounded-2xl p-8 text-center shadow-xl"
      >
        <div className="mx-auto grid size-12 place-items-center rounded-full bg-destructive/10">
          <CircleAlert className="size-6 text-destructive" aria-hidden="true" />
        </div>
        <h2 className="mt-4 text-xl font-bold tracking-tight">Something went wrong</h2>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
          The page hit an unexpected error. Any research tasks already
          submitted on the server are unaffected — you can retry right away.
        </p>
        {error.message && (
          <p className="mt-4 break-all rounded-lg bg-muted px-3 py-2 font-mono text-xs text-muted-foreground">
            {error.message}
            {error.digest ? ` (digest: ${error.digest})` : ""}
          </p>
        )}
        <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
          <Button onClick={onReset}>
            <RotateCcw aria-hidden="true" />
            Try again
          </Button>
          <Button variant="outline" asChild>
            <a href="/">
              <Home aria-hidden="true" />
              Go home
            </a>
          </Button>
        </div>
      </div>
    </main>
  );
}
