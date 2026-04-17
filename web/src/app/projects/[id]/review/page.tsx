"use client";

import { useParams } from "next/navigation";
import { EmptyState } from "@/components/ui/empty-state";
import { PageLoader } from "@/components/ui/page-loader";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { useSampleWorkspaceState } from "@/lib/sample-workspace-state";
import { SampleReviewPageContent } from "../sample-workspace-sections";

export default function ProjectReviewPage() {
  const params = useParams();
  const projectId = params.id as string;
  const { language, t } = useDashboardLanguage();
  const { sampleWorkspace, reviewDecision, setReviewDecision } = useSampleWorkspaceState(projectId, language);

  if (sampleWorkspace == null) {
    return (
      <EmptyState
        title={t("projectReview.unavailableTitle")}
        description={t("projectReview.unavailableDescription")}
      />
    );
  }

  if (!sampleWorkspace.project) {
    return (
      <PageLoader
        title={t("projectReview.loadingTitle")}
        description={t("projectReview.loadingDescription")}
      />
    );
  }

  return (
    <SampleReviewPageContent
      projectId={projectId}
      sampleWorkspace={sampleWorkspace}
      language={language}
      reviewDecision={reviewDecision}
      setReviewDecision={setReviewDecision}
    />
  );
}
