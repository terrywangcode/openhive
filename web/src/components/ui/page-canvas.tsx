import type { ReactNode } from "react";

export function PageCanvas({ children }: { children: ReactNode }) {
  return (
    <main
      data-testid="page-canvas"
      className="flex-1 min-w-0 px-4 pb-8 pt-5 sm:px-5 lg:px-6 xl:px-8"
    >
      {children}
    </main>
  );
}
