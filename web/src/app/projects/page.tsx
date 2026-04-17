import { Suspense } from "react";
import ProjectsClientPage, { ProjectsPageLoader } from "./projects-client-page";

export default function ProjectsPage() {
  return (
    <Suspense
      fallback={<ProjectsPageLoader />}
    >
      <ProjectsClientPage />
    </Suspense>
  );
}
