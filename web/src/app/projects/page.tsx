import { Suspense } from "react";
import { PageLoader } from "@/components/ui/page-loader";
import ProjectsClientPage from "./projects-client-page";

export default function ProjectsPage() {
  return (
    <Suspense
      fallback={(
        <PageLoader
          title="Loading projects"
          description="Preparing project status, health summaries, and the operations list."
        />
      )}
    >
      <ProjectsClientPage />
    </Suspense>
  );
}
