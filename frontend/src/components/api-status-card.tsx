"use client";

import { useQuery } from "@tanstack/react-query";
import { HeartPulse, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError, formatApiError, getApiBaseUrl } from "@/lib/api/client";
import { healthKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

/** Backend health card: manual /healthz ping through TanStack Query. */
export function ApiStatusCard() {
  const [healthRequested, setHealthRequested] = useState(false);

  const health = useQuery({
    queryKey: healthKeys.status(),
    queryFn: ({ signal }) => api.healthz(signal),
    enabled: healthRequested,
  });

  async function pingApi(): Promise<void> {
    setHealthRequested(true);
    const result = await health.refetch();
    if (result.data) {
      toast.success("API reachable", {
        description: `/healthz responded "${result.data.status}"`,
      });
    } else if (result.error) {
      toast.error("API unreachable", { description: formatApiError(result.error) });
    } else {
      toast.error("API unreachable", { description: "The health check failed." });
    }
  }

  const statusDotClass = health.isFetching
    ? "animate-pulse bg-warning"
    : health.data
      ? "bg-success"
      : health.error
        ? "bg-destructive"
        : "bg-muted-foreground/40";

  const statusLabel = health.isFetching
    ? "Pinging the API…"
    : health.data
      ? `Connected — /healthz says "${health.data.status}"`
      : health.error
        ? "Not connected yet"
        : "Not checked yet";

  return (
    <Card className="glass mx-auto max-w-xl text-left shadow-xl transition-transform duration-300 hover:-translate-y-1">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <HeartPulse className="size-5 text-primary" aria-hidden="true" />
          Backend status
        </CardTitle>
        <CardDescription className="break-all font-mono text-xs">
          {getApiBaseUrl()}/healthz — typed client + TanStack Query
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="flex items-center gap-2 text-sm" role="status">
            <span className={cn("size-2.5 rounded-full", statusDotClass)} aria-hidden="true" />
            {statusLabel}
          </p>
          <Button onClick={pingApi} disabled={health.isFetching}>
            {health.isFetching ? (
              <Loader2 className="animate-spin" aria-hidden="true" />
            ) : (
              <HeartPulse aria-hidden="true" />
            )}
            {health.isFetching ? "Pinging…" : "Ping API"}
          </Button>
        </div>
        {health.error instanceof ApiError && (
          <p className="mt-3 text-sm text-destructive">{formatApiError(health.error)}</p>
        )}
      </CardContent>
    </Card>
  );
}
