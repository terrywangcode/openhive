import { ProjectWorkspaceShell } from "@/components/project-workspace-shell";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Surface } from "@/components/ui/surface";
import { formatDashboardDateTime } from "@/lib/dashboard-format";
import { translateDashboardText } from "@/lib/dashboard-language";
import {
  getSampleAuditSnapshot,
  getSampleHighlightedRun,
  getSampleHighlightedSession,
  getSampleProjectCreateDraft,
  SAMPLE_AUDIT_PATH,
  SAMPLE_REVIEW_PATH,
} from "@/lib/sample-workspace";
import {
  getSampleWorkspaceCatalog,
  type SampleWorkspaceLanguageCode,
} from "@/lib/i18n/sample-workspace-catalogs";
import type { SampleWorkspaceFixture } from "@/lib/sample-workspace-types";
import type { AgentRunListItem, ConversationSessionListItem } from "@/types/api";

export function SampleProjectOverview({
  projectId,
  sampleWorkspace,
  language,
}: {
  projectId: string;
  sampleWorkspace: SampleWorkspaceFixture;
  language: SampleWorkspaceLanguageCode;
}) {
  const copy = getSampleWorkspaceCatalog(language);
  const auditSnapshot = getSampleAuditSnapshot(sampleWorkspace);
  const createDraft = getSampleProjectCreateDraft(language, sampleWorkspace);

  return (
    <ProjectWorkspaceShell
      project={sampleWorkspace.project}
      projectId={projectId}
      title={sampleWorkspace.project.project_name}
      subtitle={copy.ui.overviewSubtitle}
      actions={(
        <>
          <ActionLink href={createDraft.href} variant="accent">{copy.ui.createFromSample}</ActionLink>
          <ActionLink href={SAMPLE_REVIEW_PATH} variant="subtle">{copy.ui.openReview}</ActionLink>
          <ActionLink href={`/projects/${projectId}/runs`} variant="subtle">{copy.ui.openRuns}</ActionLink>
          <ActionLink href={SAMPLE_AUDIT_PATH} variant="subtle">{copy.ui.openAudit}</ActionLink>
        </>
      )}
    >
      <Surface tone="tint" className="space-y-3">
        <Chip tone="accent">{copy.ui.sampleBadge}</Chip>
        <p className="max-w-4xl text-sm leading-6 text-[var(--text-secondary)]">{copy.ui.sampleNote}</p>
      </Surface>

      <Surface className="space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{copy.ui.storySectionTitle}</p>
          <h2 className="mt-2 text-2xl font-semibold text-[var(--text-primary)]">{sampleWorkspace.narrative.headline}</h2>
          <p className="mt-2 max-w-4xl text-sm leading-6 text-[var(--text-secondary)]">{sampleWorkspace.narrative.summary}</p>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {sampleWorkspace.narrative.whatThisProjectDoes.map((item) => (
            <Surface key={item.key} tone="muted" padding="compact" className="space-y-2 shadow-none">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{item.title}</p>
              <p className="text-sm leading-6 text-[var(--text-secondary)]">{item.description}</p>
            </Surface>
          ))}
        </div>
      </Surface>

      <section className="grid gap-6 xl:grid-cols-[0.98fr_1.02fr]">
        <Surface className="space-y-4">
          <SectionHeading title={copy.ui.pathSectionTitle} description={copy.ui.pathSectionDescription} />
          <div className="space-y-3">
            {sampleWorkspace.narrative.recommendedPath.map((step) => (
              <div key={step.step} className="flex items-start justify-between gap-4 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                    {interpolate(copy.ui.pathStepLabel, { step: String(step.step) })}
                  </p>
                  <p className="mt-1 text-sm font-medium text-[var(--text-primary)]">{step.title}</p>
                </div>
                <ActionLink href={step.href} variant="subtle">{copy.ui.openAction}</ActionLink>
              </div>
            ))}
          </div>
        </Surface>

        <Surface className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <SectionHeading title={copy.ui.pendingSectionTitle} description={copy.ui.pendingSectionDescription} />
            <Chip tone={sampleWorkspace.review.status === "approved" ? "success" : sampleWorkspace.review.status === "rejected" ? "danger" : "warning"}>
              {getReviewStatusLabel(sampleWorkspace.review.status, language)}
            </Chip>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <InfoBlock label={copy.ui.pendingReasonLabel} value={sampleWorkspace.review.rationale} />
            <InfoBlock label={copy.ui.pendingImpactLabel} value={sampleWorkspace.review.expectedImpact} />
            <InfoBlock label={copy.ui.pendingScopeLabel} value={sampleWorkspace.review.scope} />
            <InfoBlock label={copy.ui.pendingBeforeLabel} value={sampleWorkspace.review.beforeSummary} />
          </div>
          <InfoBlock label={copy.ui.pendingAfterLabel} value={sampleWorkspace.review.afterSummary} />
          {sampleWorkspace.review.successNotice ? (
            <Surface tone="muted" padding="compact" className="shadow-none">
              <p className="text-sm text-[var(--text-secondary)]">{sampleWorkspace.review.successNotice}</p>
            </Surface>
          ) : null}
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{copy.ui.consequencesLabel}</p>
            <div className="mt-3 space-y-2">
              {sampleWorkspace.review.consequencePreview.map((item) => (
                <div key={item} className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
                  {item}
                </div>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <ActionLink href={SAMPLE_REVIEW_PATH} variant="accent">{copy.ui.openReview}</ActionLink>
            <ActionLink href={SAMPLE_AUDIT_PATH} variant="subtle">{copy.ui.openAudit}</ActionLink>
          </div>
        </Surface>
      </section>

      <section className="grid gap-6 xl:grid-cols-[1.02fr_0.98fr]">
        <Surface className="space-y-4">
          <SectionHeading title={copy.ui.systemShapeSectionTitle} description={copy.ui.systemShapeSectionDescription} />
          <div className="grid gap-3 md:grid-cols-3">
            {sampleWorkspace.narrative.systemShape.map((item) => (
              <Surface key={item.key} tone="muted" padding="compact" className="space-y-2 shadow-none">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{item.title}</p>
                <p className="text-sm leading-6 text-[var(--text-secondary)]">{item.description}</p>
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--text-primary)]">{item.metric}</p>
              </Surface>
            ))}
          </div>
        </Surface>

        <Surface className="space-y-4">
          <SectionHeading title={copy.ui.activitySectionTitle} description={copy.ui.activitySectionDescription} />
          <div className="space-y-3">
            {sampleWorkspace.narrative.recentActivity.map((activity) => (
              <div key={activity.id} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-medium text-[var(--text-primary)]">{activity.title}</p>
                    <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{activity.description}</p>
                  </div>
                  <div className="text-right text-xs text-[var(--text-tertiary)]">{formatDateTime(language, activity.timestamp)}</div>
                </div>
                {activity.href ? (
                  <div className="mt-3">
                    <ActionLink href={activity.href} variant="subtle">{copy.ui.openAction}</ActionLink>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        </Surface>
      </section>

      <Surface className="space-y-4">
        <div className="flex items-start justify-between gap-3">
          <SectionHeading title={copy.ui.auditSectionTitle} description={copy.ui.auditSectionDescription} />
          <ActionLink href={SAMPLE_AUDIT_PATH} variant="subtle">{copy.ui.openAudit}</ActionLink>
        </div>
        <div className="grid gap-3 lg:grid-cols-3">
          {auditSnapshot.map((entry) => (
            <div key={entry.change_id} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone={entry.status === "pending" ? "warning" : "neutral"}>
                  {formatSampleChangeStatusLabel(entry.status, language)}
                </Chip>
                <Chip tone={entry.change_type === "manual" ? "accent" : "neutral"}>
                  {formatSampleChangeTypeLabel(entry.change_type, language)}
                </Chip>
              </div>
              <p className="mt-3 text-sm font-medium leading-6 text-[var(--text-primary)]">{entry.description}</p>
              <p className="mt-2 text-xs text-[var(--text-secondary)]">{formatDateTime(language, entry.created_at)}</p>
            </div>
          ))}
        </div>
      </Surface>

      <SampleConversionSurface sampleWorkspace={sampleWorkspace} language={language} />
    </ProjectWorkspaceShell>
  );
}

export function SampleRunsIntro({
  sampleWorkspace,
  language,
  filteredRuns,
}: {
  sampleWorkspace: SampleWorkspaceFixture;
  language: SampleWorkspaceLanguageCode;
  filteredRuns: AgentRunListItem[];
}) {
  const copy = getSampleWorkspaceCatalog(language);
  const highlightedRun = getSampleHighlightedRun(sampleWorkspace);
  const keeperRuns = filteredRuns.filter((run) => run.role === "keeper").length;
  const scoutRuns = filteredRuns.filter((run) => run.role === "scout").length;
  const reviewLinkedRuns = filteredRuns.filter((run) => run.run_id === sampleWorkspace.review.linkedRunId).length;

  return (
    <>
      <Surface tone="tint" className="space-y-3">
        <Chip tone="accent">{copy.ui.sampleBadge}</Chip>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{copy.ui.runsBannerTitle}</h2>
        <p className="text-sm leading-6 text-[var(--text-secondary)]">{copy.ui.runsBannerDescription}</p>
      </Surface>

      <section className="grid gap-4 md:grid-cols-4">
        <MetricCard label={copy.ui.runsMetrics.total} value={String(filteredRuns.length)} helper={copy.ui.runsSubtitle} />
        <MetricCard label={copy.ui.runsMetrics.keeper} value={String(keeperRuns)} helper={copy.ui.runsMetricKeeperHelper} />
        <MetricCard label={copy.ui.runsMetrics.scouts} value={String(scoutRuns)} helper={copy.ui.runsMetricScoutsHelper} />
        <MetricCard label={copy.ui.runsMetrics.reviewLinked} value={String(reviewLinkedRuns)} helper={copy.ui.runsMetricReviewLinkedHelper} />
      </section>

      {highlightedRun ? (
        <Surface className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <SectionHeading title={copy.ui.runsHighlightTitle} description={copy.ui.runsHighlightDescription} />
            <div className="flex flex-wrap gap-2">
              <ActionLink href={`/projects/${sampleWorkspace.project.project_id}/runs/${highlightedRun.run_id}`} variant="accent">{copy.ui.openRun}</ActionLink>
              <ActionLink href={SAMPLE_REVIEW_PATH} variant="subtle">{copy.ui.openReview}</ActionLink>
              <ActionLink href={SAMPLE_AUDIT_PATH} variant="subtle">{copy.ui.openAudit}</ActionLink>
            </div>
          </div>
          <div className="grid gap-3 md:grid-cols-4">
            <InfoBlock label={copy.ui.runInfoRunLabel} value={highlightedRun.run_id} mono />
            <InfoBlock label={copy.ui.runInfoStatusLabel} value={highlightedRun.status} />
            <InfoBlock label={copy.ui.runInfoSourceLabel} value={highlightedRun.invocation_source} />
            <InfoBlock label={copy.ui.runInfoTokensLabel} value={String(highlightedRun.total_input_tokens + highlightedRun.total_output_tokens)} />
          </div>
          <InfoBlock label={sampleWorkspace.review.title} value={sampleWorkspace.review.rationale} />
        </Surface>
      ) : null}

      <Surface tone="muted" padding="compact" className="shadow-none">
        <p className="text-sm leading-6 text-[var(--text-secondary)]">{copy.ui.runsFooter}</p>
      </Surface>
    </>
  );
}

export function SampleSessionsIntro({
  sampleWorkspace,
  language,
  filteredSessions,
}: {
  sampleWorkspace: SampleWorkspaceFixture;
  language: SampleWorkspaceLanguageCode;
  filteredSessions: ConversationSessionListItem[];
}) {
  const copy = getSampleWorkspaceCatalog(language);
  const highlightedSession = getSampleHighlightedSession(sampleWorkspace);
  const localSessions = filteredSessions.filter((session) => session.source.startsWith("web_")).length;

  return (
    <>
      <Surface tone="tint" className="space-y-3">
        <Chip tone="accent">{copy.ui.sampleBadge}</Chip>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{copy.ui.sessionsBannerTitle}</h2>
        <p className="text-sm leading-6 text-[var(--text-secondary)]">{copy.ui.sessionsBannerDescription}</p>
        <p className="text-xs text-[var(--text-tertiary)]">{copy.ui.sessionsReadonlyNote}</p>
      </Surface>

      <section className="grid gap-4 md:grid-cols-3">
        <MetricCard label={copy.ui.sessionsMetricTotalLabel} value={String(filteredSessions.length)} helper={copy.ui.sessionsSubtitle} />
        <MetricCard label={copy.ui.sessionsMetricLocalLabel} value={String(localSessions)} helper={copy.ui.sessionsMetricLocalHelper} />
        <MetricCard label={copy.ui.sessionsMetricMessagesLabel} value={String(filteredSessions.reduce((sum, session) => sum + session.message_count, 0))} helper={copy.ui.sessionsMetricMessagesHelper} />
      </section>

      {highlightedSession ? (
        <Surface className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <SectionHeading title={copy.ui.sessionsHighlightTitle} description={copy.ui.sessionsHighlightDescription} />
            <div className="flex flex-wrap gap-2">
              <ActionLink href={`/projects/${sampleWorkspace.project.project_id}/sessions/${highlightedSession.session_id}`} variant="accent">{copy.ui.openTranscript}</ActionLink>
              <ActionLink href={SAMPLE_REVIEW_PATH} variant="subtle">{copy.ui.openReview}</ActionLink>
            </div>
          </div>
          <div className="grid gap-3 md:grid-cols-4">
            <InfoBlock label={copy.ui.sessionInfoConversationLabel} value={highlightedSession.counterparty_name ?? highlightedSession.agent_id} />
            <InfoBlock label={copy.ui.sessionInfoSourceLabel} value={highlightedSession.source} />
            <InfoBlock label={copy.ui.sessionInfoMessagesLabel} value={String(highlightedSession.message_count)} />
            <InfoBlock label={copy.ui.sessionInfoLastTraceLabel} value={highlightedSession.last_trace_id ?? "-"} mono />
          </div>
          <InfoBlock label={sampleWorkspace.review.title} value={highlightedSession.messages.at(-1)?.content_text ?? sampleWorkspace.review.rationale} />
        </Surface>
      ) : null}
    </>
  );
}

export function SampleReviewPageContent({
  projectId,
  sampleWorkspace,
  language,
  reviewDecision,
  setReviewDecision,
}: {
  projectId: string;
  sampleWorkspace: SampleWorkspaceFixture;
  language: SampleWorkspaceLanguageCode;
  reviewDecision: SampleWorkspaceFixture["review"]["status"];
  setReviewDecision: (decision: SampleWorkspaceFixture["review"]["status"]) => void;
}) {
  const copy = getSampleWorkspaceCatalog(language);
  const createDraft = getSampleProjectCreateDraft(language, sampleWorkspace);

  return (
    <ProjectWorkspaceShell
      project={sampleWorkspace.project}
      projectId={projectId}
      title={copy.ui.openReview}
      subtitle={copy.ui.reviewSubtitle}
      actions={(
        <>
          <ActionLink href={createDraft.href} variant="accent">{copy.ui.createFromSample}</ActionLink>
          <ActionLink href={`/projects/${projectId}/runs/${sampleWorkspace.review.linkedRunId}`} variant="subtle">{copy.ui.openRuns}</ActionLink>
          <ActionLink href={`/projects/${projectId}/sessions/${sampleWorkspace.review.linkedSessionId}`} variant="subtle">{copy.ui.openSessions}</ActionLink>
          <ActionLink href={SAMPLE_AUDIT_PATH} variant="subtle">{copy.ui.openAudit}</ActionLink>
        </>
      )}
    >
      <Surface tone="tint" className="space-y-3">
        <Chip tone={reviewDecision === "approved" ? "success" : reviewDecision === "rejected" ? "danger" : "warning"}>
          {getReviewStatusLabel(sampleWorkspace.review.status, language)}
        </Chip>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">{copy.ui.reviewBannerTitle}</h2>
        <p className="text-sm leading-6 text-[var(--text-secondary)]">{copy.ui.reviewBannerDescription}</p>
      </Surface>

      <Surface className="space-y-4">
        <div className="flex items-start justify-between gap-3">
          <SectionHeading title={copy.ui.reviewInspectorTitle} description={sampleWorkspace.review.title} />
          <Chip tone={reviewDecision === "approved" ? "success" : reviewDecision === "rejected" ? "danger" : "warning"}>
            {getReviewStatusLabel(sampleWorkspace.review.status, language)}
          </Chip>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <InfoBlock label={copy.ui.pendingReasonLabel} value={sampleWorkspace.review.rationale} />
          <InfoBlock label={copy.ui.pendingImpactLabel} value={sampleWorkspace.review.expectedImpact} />
          <InfoBlock label={copy.ui.pendingScopeLabel} value={sampleWorkspace.review.scope} />
          <InfoBlock label={copy.ui.pendingBeforeLabel} value={sampleWorkspace.review.beforeSummary} />
        </div>
        <InfoBlock label={copy.ui.pendingAfterLabel} value={sampleWorkspace.review.afterSummary} />
        {sampleWorkspace.review.successNotice ? (
          <Surface tone="muted" padding="compact" className="shadow-none">
            <p className="text-sm text-[var(--text-secondary)]">{sampleWorkspace.review.successNotice}</p>
          </Surface>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => setReviewDecision("approved")} disabled={reviewDecision === "approved"}>
            {copy.ui.reviewApproveAction}
          </Button>
          <Button variant="secondary" onClick={() => setReviewDecision("rejected")} disabled={reviewDecision === "rejected"}>
            {copy.ui.reviewRejectAction}
          </Button>
          <Button variant="secondary" onClick={() => setReviewDecision("pending")} disabled={reviewDecision === "pending"}>
            {copy.ui.reviewResetAction}
          </Button>
        </div>
      </Surface>

      <section className="grid gap-6 xl:grid-cols-[0.95fr_1.05fr]">
        <Surface className="space-y-4">
          <SectionHeading title={copy.ui.reviewEvidenceTitle} description={copy.ui.reviewEvidenceDescription} />
          <div className="grid gap-3">
            <InfoBlock label={copy.ui.reviewEvidenceRunLabel} value={sampleWorkspace.review.linkedRunId} mono />
            <InfoBlock label={copy.ui.reviewEvidenceSessionLabel} value={sampleWorkspace.review.linkedSessionId} mono />
            <div className="flex flex-wrap gap-2">
              <ActionLink href={`/projects/${projectId}/runs/${sampleWorkspace.review.linkedRunId}`} variant="subtle">{copy.ui.openRun}</ActionLink>
              <ActionLink href={`/projects/${projectId}/sessions/${sampleWorkspace.review.linkedSessionId}`} variant="subtle">{copy.ui.openTranscript}</ActionLink>
              <ActionLink href={SAMPLE_AUDIT_PATH} variant="subtle">{copy.ui.openAudit}</ActionLink>
            </div>
          </div>
        </Surface>

        <Surface className="space-y-4">
          <SectionHeading title={copy.ui.reviewConsequencesTitle} description={copy.ui.reviewConsequencesDescription} />
          <div className="space-y-2">
            {sampleWorkspace.review.consequencePreview.map((item) => (
              <div key={item} className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
                {item}
              </div>
            ))}
          </div>
          {reviewDecision === "pending" ? (
            <Surface tone="muted" padding="compact" className="shadow-none">
              <p className="text-sm text-[var(--text-secondary)]">{copy.ui.reviewActionHint}</p>
            </Surface>
          ) : null}
        </Surface>
      </section>

      <SampleConversionSurface sampleWorkspace={sampleWorkspace} language={language} />
    </ProjectWorkspaceShell>
  );
}

function SampleConversionSurface({
  sampleWorkspace,
  language,
}: {
  sampleWorkspace: SampleWorkspaceFixture;
  language: SampleWorkspaceLanguageCode;
}) {
  const copy = getSampleWorkspaceCatalog(language);
  const createDraft = getSampleProjectCreateDraft(language, sampleWorkspace);

  return (
    <Surface tone="tint" className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {copy.ui.createFromSample}
          </p>
          <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{copy.ui.conversionTitle}</h2>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{copy.ui.conversionDescription}</p>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{copy.ui.conversionFollowup}</p>
        </div>
        <ActionLink href={createDraft.href} variant="accent">{copy.ui.createFromSample}</ActionLink>
      </div>
    </Surface>
  );
}

function SectionHeading({ title, description }: { title: string; description: string }) {
  return (
    <div>
      <h2 className="text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
      <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
    </div>
  );
}

function InfoBlock({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{label}</p>
      <p className={`mt-2 text-sm leading-6 text-[var(--text-primary)] ${mono ? "break-all font-mono text-xs" : "[overflow-wrap:anywhere]"}`}>
        {value}
      </p>
    </div>
  );
}

function MetricCard({ label, value, helper }: { label: string; value: string; helper: string }) {
  return (
    <Surface tone="muted" padding="compact" className="space-y-2 shadow-none">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <div className="text-2xl font-semibold text-[var(--text-primary)]">{value}</div>
      <p className="text-xs text-[var(--text-secondary)]">{helper}</p>
    </Surface>
  );
}

function formatDateTime(language: SampleWorkspaceLanguageCode, value: string) {
  return formatDashboardDateTime(language, value);
}

function getReviewStatusLabel(status: SampleWorkspaceFixture["review"]["status"], language: SampleWorkspaceLanguageCode) {
  const copy = getSampleWorkspaceCatalog(language);
  if (status === "approved") {
    return copy.ui.reviewStatusApproved;
  }
  if (status === "rejected") {
    return copy.ui.reviewStatusRejected;
  }
  return copy.ui.reviewStatusPending;
}

function formatSampleChangeStatusLabel(
  status: SampleWorkspaceFixture["auditEntries"][number]["status"],
  language: SampleWorkspaceLanguageCode,
) {
  const keyMap: Record<
    SampleWorkspaceFixture["auditEntries"][number]["status"],
    | "projectCommon.change.status.pending"
    | "projectCommon.change.status.approved"
    | "projectCommon.change.status.rejected"
    | "projectCommon.change.status.applied"
    | "projectCommon.change.status.failed"
    | "projectCommon.change.status.suppressed"
  > = {
    pending: "projectCommon.change.status.pending",
    approved: "projectCommon.change.status.approved",
    rejected: "projectCommon.change.status.rejected",
    applied: "projectCommon.change.status.applied",
    failed: "projectCommon.change.status.failed",
    suppressed: "projectCommon.change.status.suppressed",
  };

  return translateDashboardText(language, keyMap[status]);
}

function formatSampleChangeTypeLabel(
  changeType: SampleWorkspaceFixture["auditEntries"][number]["change_type"],
  language: SampleWorkspaceLanguageCode,
) {
  const keyMap: Record<
    SampleWorkspaceFixture["auditEntries"][number]["change_type"],
    | "projectCommon.change.type.configUpdate"
    | "projectCommon.change.type.promptUpdate"
    | "projectCommon.change.type.promptTestReview"
    | "projectCommon.change.type.memoryPromotion"
    | "projectCommon.change.type.skillUpdate"
    | "projectCommon.change.type.skillInstall"
    | "projectCommon.change.type.pipelineDeploy"
    | "projectCommon.change.type.manual"
    | "projectCommon.change.type.capabilityUsage"
    | "projectCommon.change.type.businessAction"
  > = {
    config_update: "projectCommon.change.type.configUpdate",
    prompt_update: "projectCommon.change.type.promptUpdate",
    prompt_test_review: "projectCommon.change.type.promptTestReview",
    memory_promotion: "projectCommon.change.type.memoryPromotion",
    skill_update: "projectCommon.change.type.skillUpdate",
    skill_install: "projectCommon.change.type.skillInstall",
    pipeline_deploy: "projectCommon.change.type.pipelineDeploy",
    manual: "projectCommon.change.type.manual",
    capability_usage: "projectCommon.change.type.capabilityUsage",
    business_action: "projectCommon.change.type.businessAction",
  };

  return translateDashboardText(language, keyMap[changeType]);
}

function interpolate(template: string, values: Record<string, string>) {
  return Object.entries(values).reduce(
    (result, [key, value]) => result.replaceAll(`{${key}}`, value),
    template,
  );
}
