"use client";

import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { GovernedChangeReviewPanel } from "@/components/governed-change-review-panel";
import { SkillAssignmentAuditSummary } from "@/components/skill-assignment-audit-summary";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import {
  translateDashboardText,
  type DashboardLanguageCode,
  type DashboardTranslationKey,
  type DashboardTranslationValues,
} from "@/lib/dashboard-language";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime, formatDashboardRelativeTime } from "@/lib/dashboard-format";
import type { ChangeRecord } from "@/types/api";
import type { ChangeDecisionResult } from "@/types/api";

export const QUEEN_AGENT_ID = "queen:__platform__";

const AUDIT_CHANGE_TYPE_KEYS: Record<ChangeRecord["change_type"], DashboardTranslationKey> = {
  config_update: "audit.enum.changeType.config_update",
  prompt_update: "audit.enum.changeType.prompt_update",
  prompt_test_review: "audit.enum.changeType.prompt_test_review",
  memory_promotion: "audit.enum.changeType.memory_promotion",
  skill_update: "audit.enum.changeType.skill_update",
  skill_install: "audit.enum.changeType.skill_install",
  pipeline_deploy: "audit.enum.changeType.pipeline_deploy",
  manual: "audit.enum.changeType.manual",
  capability_usage: "audit.enum.changeType.capability_usage",
  business_action: "audit.enum.changeType.business_action",
};

const AUDIT_TRIGGERED_BY_KEYS: Record<ChangeRecord["triggered_by"], DashboardTranslationKey> = {
  admin: "audit.enum.triggeredBy.admin",
  keeper: "audit.enum.triggeredBy.keeper",
  pm: "audit.enum.triggeredBy.pm",
  system: "audit.enum.triggeredBy.system",
  validator: "audit.enum.triggeredBy.validator",
};

const AUDIT_STATUS_KEYS: Record<ChangeRecord["status"], DashboardTranslationKey> = {
  pending: "audit.enum.status.pending",
  approved: "audit.enum.status.approved",
  rejected: "audit.enum.status.rejected",
  applied: "audit.enum.status.applied",
  failed: "audit.enum.status.failed",
  suppressed: "audit.enum.status.suppressed",
};

export const STATUS_TONES: Record<ChangeRecord["status"], "success" | "warning" | "danger" | "neutral" | "info"> = {
  pending: "warning",
  approved: "info",
  rejected: "danger",
  applied: "success",
  failed: "danger",
  suppressed: "neutral",
};

export function AuditMobileRecordList({
  changes,
  activeChangeId,
  onSelect,
}: {
  changes: ChangeRecord[];
  activeChangeId: string | null;
  onSelect: (change: ChangeRecord) => void;
}) {
  const { language, t } = useDashboardLanguage();

  return (
    <div className="space-y-3 md:hidden">
      {changes.map((change) => {
        const isActive = activeChangeId === change.change_id;

        return (
          <article
            key={change.change_id}
            className={`overflow-hidden rounded-[1rem] border ${
              isActive
                ? "border-[var(--border-strong)] bg-[var(--surface-panel-tint)]"
                : "border-[var(--border-subtle)] bg-[var(--surface-panel)]"
            }`}
          >
            <button
              type="button"
              onClick={() => onSelect(change)}
              className="flex w-full cursor-pointer flex-col gap-3 px-4 py-4 text-left"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone={change.project_id == null ? "accent" : "neutral"}>
                  {getChangeTypeLabel(language, change.change_type)}
                </Chip>
                <StatusBadge label={getAuditStatusLabel(language, change.status)} tone={STATUS_TONES[change.status]} />
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-semibold leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
                  {change.description || t("audit.records.noDescription")}
                </h3>
                <div className="grid gap-2 text-xs text-[var(--text-secondary)]">
                  <p>{formatScopeLabel(language, change.project_id)}</p>
                  <p>{getActorLabel(change, language)}</p>
                  <p className="break-all font-mono">{change.agent_id}</p>
                  <p>{formatDateTime(change.created_at, language)}</p>
                </div>
              </div>
            </button>
            {getQueenRunHref(change) ? (
              <div className="border-t border-[var(--border-subtle)] px-4 py-3">
                <ActionLink
                  href={getQueenRunHref(change) ?? "/admin"}
                  variant="subtle"
                  className="px-2.5 text-[0.78rem]"
                >
                  {t("audit.records.openRun")}
                </ActionLink>
              </div>
            ) : null}
          </article>
        );
      })}
    </div>
  );
}

export function AuditInspectorPanel({
  change,
  acting = false,
  actionResult = null,
  actionError = null,
  onApprove,
  onReject,
}: {
  change: ChangeRecord | null;
  acting?: boolean;
  actionResult?: ChangeDecisionResult | null;
  actionError?: string | null;
  onApprove?: () => void;
  onReject?: () => void;
}) {
  const { language, t } = useDashboardLanguage();

  if (!change) {
    return (
      <Surface className="min-w-0 space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("audit.records.selectedEvent")}
          </p>
          <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("audit.records.inspector")}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("audit.records.inspectorDescription")}
          </p>
        </div>
        <EmptyState
          title={t("audit.records.noRowTitle")}
          description={t("audit.records.noRowDescription")}
        />
      </Surface>
    );
  }

  const descriptionCopy = getInspectorDescriptionCopy(change.description, language);

  return (
    <Surface className="min-w-0 space-y-5">
      <div className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("audit.records.selectedEvent")}
          </p>
          <StatusBadge label={getAuditStatusLabel(language, change.status)} tone={STATUS_TONES[change.status]} className="shrink-0" />
        </div>
        <div className="min-w-0 w-full">
          <div className="w-full max-w-full space-y-2.5 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
            <h2 className="max-w-full whitespace-pre-wrap break-words text-[0.82rem] font-medium leading-6 tracking-[-0.01em] text-[var(--text-primary)] [overflow-wrap:anywhere] sm:text-[0.9rem] xl:text-[0.95rem]">
              {descriptionCopy.headline}
            </h2>
            {descriptionCopy.details ? (
              <p className="text-[0.74rem] leading-5 text-[var(--text-secondary)] whitespace-pre-wrap break-words [overflow-wrap:anywhere] sm:text-xs">
                {descriptionCopy.details}
              </p>
            ) : null}
          </div>
          <p className="mt-1 max-w-prose text-sm text-[var(--text-secondary)]">
            {t("audit.records.escalationDescription")}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Chip tone={change.project_id == null ? "accent" : "neutral"}>{getChangeTypeLabel(language, change.change_type)}</Chip>
        <Chip tone="neutral">{getActorLabel(change, language)}</Chip>
        <Chip tone="neutral">{formatScopeLabel(language, change.project_id)}</Chip>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <InspectorField label={t("audit.records.scope")} value={change.project_id ?? t("audit.records.platformScope")} />
        <InspectorField label={t("audit.records.changeType")} value={getChangeTypeLabel(language, change.change_type)} />
        <InspectorField label={t("audit.records.triggeredByLabel")} value={getActorLabel(change, language)} />
        <InspectorField label={t("audit.records.agentId")} value={change.agent_id} mono />
        <InspectorField label={t("audit.records.time")} value={formatRelativeTime(change.created_at, language)} />
        <InspectorField label={t("audit.records.changeId")} value={change.change_id} mono />
      </div>

      <SkillAssignmentAuditSummary change={change} />

      <GovernedChangeReviewPanel
        change={change}
        projectId={change.project_id}
        acting={acting}
        actionResult={actionResult}
        actionError={actionError}
        onApprove={onApprove}
        onReject={onReject}
      />

      <div className="space-y-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("audit.records.nextAction")}
          </p>
          <h3 className="mt-1 text-base font-semibold text-[var(--text-primary)]">{t("audit.records.reviewInContext")}</h3>
        </div>
        <div className="grid gap-3">
          <ActionCard
            badge={t("audit.records.review")}
            title={getQueenRunHref(change) ? t("audit.records.openChangeDetail") : t("audit.records.openRelatedProject")}
            description={getQueenRunHref(change) ? t("audit.records.reviewRunDescription") : t("audit.records.reviewProjectDescription")}
            href={getPrimaryActionHref(change)}
          />
          <ActionCard
            badge={change.related_trace_id ? t("audit.records.trace") : t("audit.records.audit")}
            title={t("audit.records.traceLinkedActivity")}
            description={t("audit.records.traceDescription")}
            href={getSecondaryActionHref(change)}
          />
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("audit.records.diffPayload")}</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("audit.records.diffDescription")}
            </p>
          </div>
          {change.diff_content ? (
            <Chip tone="neutral">{change.diff_content.split("\n").length} {t("audit.records.lines")}</Chip>
          ) : null}
        </div>
        {change.diff_content ? (
          <div className="overflow-hidden rounded-[1.25rem] border border-[color:rgba(255,255,255,0.08)] bg-[var(--text-primary)]">
            <div className="border-b border-[color:rgba(255,255,255,0.08)] px-3 py-2 text-[11px] font-medium tracking-[0.04em] text-slate-300 sm:px-4">
              {t("audit.records.wrappedNotice")}
            </div>
            <pre className="max-h-[24rem] overflow-auto p-3 text-[11px] leading-5 text-white sm:p-4 sm:text-xs sm:leading-6">
              {change.diff_content.split("\n").map((line, index) => (
                <span
                  key={`${change.change_id}-${index}`}
                  className={`block whitespace-pre-wrap break-words md:whitespace-pre ${diffLineTone(line)}`}
                >
                  {line || " "}
                </span>
              ))}
            </pre>
          </div>
        ) : (
          <EmptyState
            title={t("audit.records.noDiffTitle")}
            description={t("audit.records.noDiffDescription")}
          />
        )}
      </div>
    </Surface>
  );
}

function ActionCard({
  badge,
  title,
  description,
  href,
}: {
  badge: string;
  title: string;
  description: string;
  href: string;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <span className="inline-flex rounded-full bg-[var(--surface-panel)] px-2.5 py-1 text-[11px] font-semibold text-[var(--text-secondary)]">
        {badge}
      </span>
      <h4 className="mt-3 text-sm font-semibold text-[var(--text-primary)]">{title}</h4>
      <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      <div className="mt-3">
        <ActionLink href={href} variant="subtle">
          {t("audit.records.open")}
        </ActionLink>
      </div>
    </div>
  );
}

function InspectorField({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="min-w-0 rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</p>
      <p
        className={`mt-2 text-sm text-[var(--text-primary)] ${
          mono
            ? "break-all whitespace-normal font-mono text-xs leading-5"
            : "font-medium [overflow-wrap:anywhere]"
        }`}
      >
        {value}
      </p>
    </div>
  );
}

function diffLineTone(line: string) {
  if (line.startsWith("+")) {
    return "text-emerald-300";
  }
  if (line.startsWith("-")) {
    return "text-rose-300";
  }
  if (line.startsWith("@@")) {
    return "text-sky-300";
  }
  return "text-slate-200";
}

export function getChangeTypeLabel(language: DashboardLanguageCode, changeType: ChangeRecord["change_type"]) {
  return translateAuditText(language, AUDIT_CHANGE_TYPE_KEYS[changeType]);
}

export function getActorLabel(change: ChangeRecord, language: DashboardLanguageCode) {
  if (change.agent_id === QUEEN_AGENT_ID) {
    return translateAuditText(language, "audit.enum.triggeredBy.queen");
  }
  return translateAuditText(language, AUDIT_TRIGGERED_BY_KEYS[change.triggered_by]);
}

export function getAuditStatusLabel(language: DashboardLanguageCode, status: ChangeRecord["status"]) {
  return translateAuditText(language, AUDIT_STATUS_KEYS[status]);
}

export function formatDateTime(value: string, language: DashboardLanguageCode = "en") {
  return formatDashboardDateTime(language, value);
}

export function getQueenRunHref(change: ChangeRecord) {
  return change.agent_id === QUEEN_AGENT_ID && change.related_run_id
    ? `/admin?queenRun=${encodeURIComponent(change.related_run_id)}`
    : null;
}

function getPrimaryActionHref(change: ChangeRecord) {
  return getQueenRunHref(change) ?? (change.project_id ? `/projects/${encodeURIComponent(change.project_id)}` : "/audit");
}

function getSecondaryActionHref(change: ChangeRecord) {
  if (change.project_id) {
    return `/projects/${encodeURIComponent(change.project_id)}`;
  }
  return getQueenRunHref(change) ?? "/admin";
}

function formatRelativeTime(value: string, language: DashboardLanguageCode) {
  return formatDashboardRelativeTime(language, value);
}

function formatScopeLabel(language: DashboardLanguageCode, projectId: string | null | undefined) {
  return projectId
    ? translateAuditText(language, "audit.records.projectScope", { projectId })
    : translateAuditText(language, "audit.records.platformScope");
}

function getInspectorDescriptionCopy(description: string | null, language: DashboardLanguageCode) {
  const fallback = translateAuditText(language, "audit.records.noDescription");
  const value = description?.trim();

  if (!value) {
    return { headline: fallback, details: "" };
  }

  const lines = value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

  if (lines.length > 1) {
    return {
      headline: lines[0] ?? fallback,
      details: lines.slice(1).join("\n"),
    };
  }

  const breakpoint = findInspectorDescriptionBreakpoint(value);
  if (breakpoint === -1) {
    return { headline: value, details: "" };
  }

  return {
    headline: value.slice(0, breakpoint).trim(),
    details: value.slice(breakpoint).trim(),
  };
}

function findInspectorDescriptionBreakpoint(value: string) {
  if (value.length < 72) {
    return -1;
  }

  const preferredMarkers = [": ", ". ", "; ", " Allowed:", " Details:", " cwd:", " exit_code:"];
  for (const marker of preferredMarkers) {
    const index = value.indexOf(marker);
    if (index >= 18 && index <= 120) {
      return marker.startsWith(" ") ? index : index + marker.length;
    }
  }

  const commaIndex = value.indexOf(", ");
  if (commaIndex >= 32 && commaIndex <= 110) {
    return commaIndex + 2;
  }

  return -1;
}

function translateAuditText(
  language: DashboardLanguageCode,
  key: DashboardTranslationKey,
  values?: DashboardTranslationValues,
) {
  return translateDashboardText(language, key, values);
}
