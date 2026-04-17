import { describe, expect, it } from "vitest";

import {
  applySampleReviewDecision,
  buildSampleProjectCreateHref,
  getSampleAuditSnapshot,
  getSampleHighlightedRun,
  getSampleHighlightedRunDetail,
  getSampleHighlightedSession,
  getSampleProjectCreateDraft,
  getSampleProjectSummary,
  isSampleProjectCreateSource,
  SAMPLE_PROJECT_ID,
  SAMPLE_REVIEW_PATH,
  SAMPLE_TEMPLATE_KEY,
  SAMPLE_WORKSPACE,
} from "@/lib/sample-workspace";
import { sampleWorkspaceCatalogs } from "@/lib/i18n/sample-workspace-catalogs";
import { isSampleProjectId, loadSampleWorkspace } from "@/lib/sample-workspace-loader";

describe("sample workspace fixture", () => {
  it("matches the documented Customer Signal Monitor contract", () => {
    expect(SAMPLE_WORKSPACE.sampleId).toBe("customer-signal-monitor");
    expect(SAMPLE_WORKSPACE.project.project_id).toBe(SAMPLE_PROJECT_ID);
    expect(SAMPLE_WORKSPACE.project.project_name).toBe("Customer Signal Monitor");
    expect(SAMPLE_WORKSPACE.project.scouts).toHaveLength(2);
    expect(SAMPLE_WORKSPACE.runs).toHaveLength(5);
    expect(SAMPLE_WORKSPACE.sessions).toHaveLength(3);
    expect(SAMPLE_WORKSPACE.auditEntries).toHaveLength(5);
    expect(SAMPLE_WORKSPACE.metrics.data_points).toHaveLength(7);
    expect(SAMPLE_WORKSPACE.review.pendingChangeId).toBe("change-sample-threshold-update");
    expect(SAMPLE_WORKSPACE.templates[0]?.key).toBe(SAMPLE_TEMPLATE_KEY);
    expect(SAMPLE_WORKSPACE.narrative.recommendedPath.map((step) => step.href)).toEqual([
      `/projects/${SAMPLE_PROJECT_ID}`,
      `/projects/${SAMPLE_PROJECT_ID}/runs`,
      `/projects/${SAMPLE_PROJECT_ID}/sessions`,
      SAMPLE_REVIEW_PATH,
    ]);
  });

  it("exposes selectors for the linked run, run detail, session, and audit snapshot", () => {
    const highlightedRun = getSampleHighlightedRun();
    const highlightedRunDetail = getSampleHighlightedRunDetail();
    const highlightedSession = getSampleHighlightedSession();
    const auditSnapshot = getSampleAuditSnapshot();

    expect(highlightedRun?.run_id).toBe(SAMPLE_WORKSPACE.review.linkedRunId);
    expect(highlightedRunDetail?.run_id).toBe(SAMPLE_WORKSPACE.review.linkedRunId);
    expect(highlightedSession?.session_id).toBe(SAMPLE_WORKSPACE.review.linkedSessionId);
    expect(auditSnapshot.map((entry) => entry.change_id)).toEqual([
      "change-sample-threshold-update",
      "change-sample-risk-review-opened",
      "change-sample-scout-taxonomy-refresh",
    ]);
  });

  it("derives a project summary for welcome and list surfaces", () => {
    const summary = getSampleProjectSummary();

    expect(summary.project_id).toBe(SAMPLE_PROJECT_ID);
    expect(summary.keeper_status).toBe("active");
    expect(summary.scout_count).toBe(2);
    expect(summary.today_negative_count).toBe(18);
    expect(summary.pending_feedback_count).toBe(1);
  });
});

describe("sample workspace loader", () => {
  it("recognizes the dedicated sample project id", () => {
    expect(isSampleProjectId(SAMPLE_PROJECT_ID)).toBe(true);
    expect(isSampleProjectId("proj-001")).toBe(false);
  });

  it("returns a defensive clone so callers cannot mutate the shared fixture", () => {
    const loaded = loadSampleWorkspace(SAMPLE_PROJECT_ID);
    expect(loaded).not.toBeNull();

    loaded!.project.project_name = "Mutated";
    loaded!.review.status = "approved";

    const reloaded = loadSampleWorkspace(SAMPLE_PROJECT_ID);
    expect(reloaded?.project.project_name).toBe("Customer Signal Monitor");
    expect(reloaded?.review.status).toBe("pending");
    expect(loadSampleWorkspace("proj-001")).toBeNull();
  });

  it("can resolve the sample fixture through the catalog-driven language path", () => {
    const localized = loadSampleWorkspace(SAMPLE_PROJECT_ID, "zh-CN");

    expect(localized?.project.project_name).toBe("客户信号监控");
    expect(localized?.review.title).toBe("收紧安全投诉的升级阈值");
    expect(localized?.narrative.headline).toBe("通过一个项目看懂 OpenHive 如何运行与治理");
  });

  it("keeps every localized sample catalog aligned with the English keys", () => {
    const baseUiKeys = Object.keys(sampleWorkspaceCatalogs.en.ui).sort();

    (Object.keys(sampleWorkspaceCatalogs) as Array<keyof typeof sampleWorkspaceCatalogs>).forEach((locale) => {
      expect(Object.keys(sampleWorkspaceCatalogs[locale].ui).sort()).toEqual(baseUiKeys);
    });
  });
});

describe("sample project creation draft", () => {
  it("builds a reusable create-project draft from the sample fixture", () => {
    const draft = getSampleProjectCreateDraft();

    expect(draft.sourceProjectId).toBe(SAMPLE_PROJECT_ID);
    expect(draft.template.key).toBe(SAMPLE_TEMPLATE_KEY);
    expect(draft.projectName).toBe("Customer Signal Monitor Pilot");
    expect(draft.keywords).toEqual(["customer safety", "complaint triage", "escalation review"]);
    expect(draft.href).toBe(buildSampleProjectCreateHref(SAMPLE_PROJECT_ID));
  });

  it("keeps the create-project draft localized for other dashboard languages", () => {
    const draft = getSampleProjectCreateDraft("zh-CN");

    expect(draft.projectName).toBe("客户信号监控试运行");
    expect(draft.keywords).toEqual(["客户安全", "投诉分诊", "升级评审"]);
  });

  it("recognizes the sample create-project route marker", () => {
    expect(isSampleProjectCreateSource("sample", SAMPLE_PROJECT_ID)).toBe(true);
    expect(isSampleProjectCreateSource("sample", "proj-001")).toBe(false);
    expect(isSampleProjectCreateSource(null, SAMPLE_PROJECT_ID)).toBe(false);
  });
});

describe("sample review decisions", () => {
  it("updates audit state without mutating the original fixture when approved", () => {
    const approved = applySampleReviewDecision(SAMPLE_WORKSPACE, "approved");

    expect(approved).not.toBe(SAMPLE_WORKSPACE);
    expect(approved.review.status).toBe("approved");
    expect(approved.review.successNotice).toMatch(/governed project rollout path/i);
    expect(approved.auditEntries[0]?.change_id).toBe("change-sample-threshold-update-approved");
    expect(approved.auditEntries[1]?.status).toBe("approved");
    expect(approved.project.recent_changes[0]?.change_id).toBe("change-sample-threshold-update-approved");
    expect(approved.narrative.recentActivity[0]?.title).toBe("Review approved");
    expect(getSampleAuditSnapshot(approved).map((entry) => entry.change_id)).toEqual([
      "change-sample-threshold-update-approved",
      "change-sample-threshold-update",
      "change-sample-risk-review-opened",
    ]);

    expect(SAMPLE_WORKSPACE.review.status).toBe("pending");
    expect(SAMPLE_WORKSPACE.auditEntries[0]?.change_id).toBe("change-sample-threshold-update");
  });

  it("can also reject the pending change and reset back to the baseline state", () => {
    const rejected = applySampleReviewDecision(SAMPLE_WORKSPACE, "rejected");
    const reset = applySampleReviewDecision(rejected, "pending");

    expect(rejected.review.status).toBe("rejected");
    expect(rejected.auditEntries[0]?.change_id).toBe("change-sample-threshold-update-rejected");
    expect(rejected.auditEntries[1]?.status).toBe("rejected");
    expect(rejected.narrative.recentActivity[0]?.title).toBe("Review rejected");

    expect(reset.review.status).toBe("pending");
    expect(reset.auditEntries[0]?.change_id).toBe("change-sample-threshold-update");
    expect(reset.project.recent_changes[0]?.change_id).toBe("change-sample-threshold-update");
  });

  it("uses localized review copy when a decision is applied in another dashboard language", () => {
    const localized = loadSampleWorkspace(SAMPLE_PROJECT_ID, "zh-CN");
    expect(localized).not.toBeNull();

    const approved = applySampleReviewDecision(localized!, "approved", "zh-CN");

    expect(approved.review.successNotice).toBe("已批准。示例现在展示了一个受治理的项目发布路径。");
    expect(approved.auditEntries[0]?.description).toBe("预览操作员已批准安全升级阈值调整。");
    expect(approved.narrative.recentActivity[0]?.title).toBe("评审已批准");
  });
});
