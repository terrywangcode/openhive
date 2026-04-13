"use client";

import { useParams } from "next/navigation";
import { EmptyState } from "@/components/ui/empty-state";
import { PageLoader } from "@/components/ui/page-loader";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { loadSampleWorkspace } from "@/lib/sample-workspace-loader";
import { SampleReviewPageContent } from "../sample-workspace-sections";

export default function ProjectReviewPage() {
  const params = useParams();
  const projectId = params.id as string;
  const { language } = useDashboardLanguage();
  const sampleWorkspace = loadSampleWorkspace(projectId, language);

  if (sampleWorkspace == null) {
    return (
      <EmptyState
        title="Review surface unavailable"
        description="This project does not expose the guided sample review surface."
      />
    );
  }

  if (!sampleWorkspace.project) {
    return (
      <PageLoader
        title="Loading sample review"
        description="Preparing the pending change summary and linked evidence for this sample project."
      />
    );
  }

  return (
    <SampleReviewPageContent
      projectId={projectId}
      sampleWorkspace={sampleWorkspace}
      language={language}
    />
  );
}
