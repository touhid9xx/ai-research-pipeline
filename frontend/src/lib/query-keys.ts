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
