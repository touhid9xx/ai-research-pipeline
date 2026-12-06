import { FlaskConical } from "lucide-react";

import { ThemeToggle } from "@/components/theme-toggle";
import { Badge } from "@/components/ui/badge";

/** Sticky glass header with brand mark, stage badge, and theme toggle. */
export function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/70 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <div
            className="bg-hero-gradient grid size-9 place-items-center rounded-lg text-primary-foreground shadow-md shadow-primary/30"
            aria-hidden="true"
          >
            <FlaskConical className="size-5" />
          </div>
          <p className="text-base font-bold tracking-tight sm:text-lg">
            Agentic<span className="text-gradient">Research</span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="secondary" className="hidden sm:inline-flex">
            Backend B2 · Frontend F2
          </Badge>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
