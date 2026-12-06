/**
 * TanStack Query key factories (Frontend rule 32) — one per resource so
 * invalidation stays precise: queryClient.invalidateQueries({
 *   queryKey: researchKeys.status(id) }).
 */
export const healthKeys = {
  all: ["health"] as const,
  status: () => [...healthKeys.all, "status"] as const,
  ready: () => [...healthKeys.all, "ready"] as const,
};

export const researchKeys = {
  all: ["research"] as const,
  status: (taskId: string) => [...researchKeys.all, taskId, "status"] as const,
  events: (taskId: string) => [...researchKeys.all, taskId, "events"] as const,
};
