/** TanStack Query key factories — one per resource so invalidation stays precise. */
export const healthKeys = {
  all: ["health"] as const,
  status: () => [...healthKeys.all, "status"] as const,
};

export const researchKeys = {
  all: ["research"] as const,
  status: (taskId: string) => [...researchKeys.all, taskId, "status"] as const,
};
