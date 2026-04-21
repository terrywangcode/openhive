import type {
  AgentRunDetail,
  AgentRunListItem,
  ChangeRecord,
  ConversationSessionDetail,
  MetricsData,
  ProjectDetail,
  TemplateInfo,
} from "@/types/api";

export type SampleWorkspaceId = "operations-review-sample";

export type SampleNarrativeCardKey = "detect" | "propose" | "govern";

export type SampleSystemShapeKey = "keeper" | "scouts" | "workflow";

export type SampleReviewDecision = "pending" | "approved" | "rejected";

export type SampleNarrative = {
  headline: string;
  summary: string;
  whatThisProjectDoes: Array<{
    key: SampleNarrativeCardKey;
    title: string;
    description: string;
  }>;
  recommendedPath: Array<{
    step: number;
    title: string;
    href: string;
  }>;
  systemShape: Array<{
    key: SampleSystemShapeKey;
    title: string;
    description: string;
    metric: string;
  }>;
  recentActivity: Array<{
    id: string;
    title: string;
    description: string;
    href?: string;
    timestamp: string;
  }>;
  auditSnapshotIds: string[];
};

export type SampleReviewState = {
  pendingChangeId: string;
  linkedRunId: string;
  linkedSessionId: string;
  status: SampleReviewDecision;
  title: string;
  rationale: string;
  expectedImpact: string;
  scope: string;
  beforeSummary: string;
  afterSummary: string;
  consequencePreview: string[];
  successNotice?: string;
};

export type SampleWorkspaceFixture = {
  sampleId: SampleWorkspaceId;
  project: ProjectDetail;
  metrics: MetricsData;
  runs: AgentRunListItem[];
  runDetails?: Record<string, AgentRunDetail>;
  sessions: ConversationSessionDetail[];
  auditEntries: ChangeRecord[];
  templates: TemplateInfo[];
  narrative: SampleNarrative;
  review: SampleReviewState;
};

export type SampleProjectCreateDraft = {
  sourceProjectId: string;
  template: TemplateInfo;
  projectName: string;
  keywords: string[];
  href: string;
};
