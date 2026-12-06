import { Hero } from "@/components/hero";
import { SiteHeader } from "@/components/site-header";

/**
 * Home page: vibrant hero over animated gradient blobs, glass header,
 * F2 static research shell (topic card + empty/skeleton report states),
 * live backend-status card. Backend wiring for research lands in F4.
 */
export default function HomePage() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-background text-foreground">
      {/* Animated ambient gradient blobs (color from tokens only) */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <div className="motion-safe:animate-float-slow absolute -top-36 left-1/2 size-96 -translate-x-1/2 rounded-full bg-primary/25 blur-3xl" />
        <div className="motion-safe:animate-float-slow absolute -right-32 top-64 size-80 rounded-full bg-chart-3/20 blur-3xl" />
        <div className="motion-safe:animate-float-slow absolute -left-36 bottom-0 size-80 rounded-full bg-chart-2/20 blur-3xl" />
      </div>

      <div className="relative">
        <SiteHeader />
        <main>
          <Hero />
        </main>
        <footer className="border-t">
          <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-8 text-xs text-muted-foreground sm:flex-row sm:px-6">
            <p>Agentic Research Pipeline — built learn-by-doing, stage by stage.</p>
            <p>FastAPI · Redis · Kafka · Celery · LangGraph · Next.js 15</p>
          </div>
        </footer>
      </div>
    </div>
  );
}
