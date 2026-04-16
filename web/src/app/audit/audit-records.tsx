"use client";

import { ActionLink } from "@/components/ui/action-link";
import { Chip } from "@/components/ui/chip";
import { EmptyState } from "@/components/ui/empty-state";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { formatDashboardDateTime, formatDashboardRelativeTime } from "@/lib/dashboard-format";
import type { DashboardLanguageCode } from "@/lib/dashboard-language";
import type { ChangeRecord } from "@/types/api";

export const QUEEN_AGENT_ID = "queen:__platform__";

const COPY = {
  en: {
    changeTypes: {
      config_update: "Config update",
      prompt_update: "Prompt update",
      skill_update: "Skill update",
      skill_install: "Skill install",
      forager_deploy: "Forager deploy",
      manual: "Manual",
    },
    triggeredBy: {
      keeper: "Keeper",
      pm: "PM",
      system: "System",
      validator: "Validator",
      queen: "Queen",
    },
    noDescription: "No description",
    projectScope: "Project {projectId}",
    platformScope: "Platform scope",
    openRun: "Open run",
    selectedEvent: "Selected event",
    inspector: "Inspector",
    inspectorDescription: "Select a row to inspect its metadata, linked run, and exact diff payload.",
    noRowTitle: "No row selected",
    noRowDescription: "Choose an audit record from the table to inspect its details here.",
    escalationDescription: "Escalation, metadata, and next actions.",
    scope: "Scope",
    changeType: "Change type",
    triggeredByLabel: "Triggered by",
    agentId: "Agent ID",
    time: "Time",
    changeId: "Change ID",
    nextAction: "Next action",
    reviewInContext: "Review in context",
    review: "Review",
    openChangeDetail: "Open change detail",
    openRelatedProject: "Open related project",
    reviewRunDescription: "Inspect the diff payload, approvals, and linked Queen run details.",
    reviewProjectDescription: "Jump back to the related project workspace and continue the operational review.",
    trace: "Trace",
    audit: "Audit",
    traceLinkedActivity: "Trace linked activity",
    traceDescription: "Follow this event into runs, traces, or project settings with the same shared dashboard flow.",
    open: "Open",
    diffPayload: "Diff payload",
    diffDescription: "Review the exact payload that changed before jumping into the related trace.",
    lines: "lines",
    wrappedNotice: "Wrapped on small screens. Scroll remains available for longer payloads.",
    noDiffTitle: "No diff payload",
    noDiffDescription: "This change does not include a diff blob, but the metadata above still captures when and why it happened.",
  },
  "zh-CN": {
    changeTypes: {
      config_update: "配置更新",
      prompt_update: "提示词更新",
      skill_update: "技能更新",
      skill_install: "技能安装",
      forager_deploy: "Forager 部署",
      manual: "手动操作",
    },
    triggeredBy: {
      keeper: "Keeper",
      pm: "PM",
      system: "系统",
      validator: "验证器",
      queen: "Queen",
    },
    noDescription: "无描述",
    projectScope: "项目 {projectId}",
    platformScope: "平台范围",
    openRun: "打开运行记录",
    selectedEvent: "已选事件",
    inspector: "检查器",
    inspectorDescription: "选择一行以查看其元数据、关联运行记录和精确 diff 内容。",
    noRowTitle: "尚未选择记录",
    noRowDescription: "从表格中选择一条审计记录，在这里查看详情。",
    escalationDescription: "查看升级信息、元数据和下一步动作。",
    scope: "范围",
    changeType: "变更类型",
    triggeredByLabel: "触发方",
    agentId: "Agent ID",
    time: "时间",
    changeId: "变更 ID",
    nextAction: "下一步动作",
    reviewInContext: "结合上下文查看",
    review: "评审",
    openChangeDetail: "打开变更详情",
    openRelatedProject: "打开相关项目",
    reviewRunDescription: "查看 diff 内容、审批信息以及关联的 Queen 运行详情。",
    reviewProjectDescription: "返回相关项目工作区，继续进行运营评审。",
    trace: "追踪",
    audit: "审计",
    traceLinkedActivity: "追踪关联活动",
    traceDescription: "沿着同一套控制台流程继续查看该事件关联的运行、追踪或项目设置。",
    open: "打开",
    diffPayload: "Diff 内容",
    diffDescription: "在跳转到相关追踪之前，先查看精确变更内容。",
    lines: "行",
    wrappedNotice: "小屏幕下会自动换行；更长的内容仍可滚动查看。",
    noDiffTitle: "没有 diff 内容",
    noDiffDescription: "该变更不包含 diff 文本，但上面的元数据仍然记录了变更发生的时间和原因。",
  },
} as const;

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
  const { language } = useDashboardLanguage();
  const copy = COPY[language];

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
                <StatusBadge label={change.status} tone={STATUS_TONES[change.status]} />
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-semibold leading-5 text-[var(--text-primary)] [overflow-wrap:anywhere]">
                  {change.description || copy.noDescription}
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
                  {copy.openRun}
                </ActionLink>
              </div>
            ) : null}
          </article>
        );
      })}
    </div>
  );
}

export function AuditInspectorPanel({ change }: { change: ChangeRecord | null }) {
  const { language } = useDashboardLanguage();
  const copy = COPY[language];

  if (!change) {
    return (
      <Surface className="min-w-0 space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {copy.selectedEvent}
          </p>
          <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{copy.inspector}</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {copy.inspectorDescription}
          </p>
        </div>
        <EmptyState
          title={copy.noRowTitle}
          description={copy.noRowDescription}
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
            {copy.selectedEvent}
          </p>
          <StatusBadge label={change.status} tone={STATUS_TONES[change.status]} className="shrink-0" />
        </div>
        <div className="min-w-0 w-full">
          <div className="w-full max-w-full rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2.5">
            <h2 className="max-w-full text-[0.82rem] font-medium leading-[1.42] tracking-[-0.01em] text-[var(--text-primary)] [overflow-wrap:anywhere] sm:text-[0.9rem] xl:text-[0.95rem]">
              {descriptionCopy.headline}
            </h2>
            {descriptionCopy.details ? (
              <p className="mt-2 text-[0.74rem] leading-5 text-[var(--text-secondary)] whitespace-pre-wrap [overflow-wrap:anywhere] sm:text-xs">
                {descriptionCopy.details}
              </p>
            ) : null}
          </div>
          <p className="mt-1 max-w-prose text-sm text-[var(--text-secondary)]">
            {copy.escalationDescription}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Chip tone={change.project_id == null ? "accent" : "neutral"}>{getChangeTypeLabel(language, change.change_type)}</Chip>
        <Chip tone="neutral">{getActorLabel(change, language)}</Chip>
        <Chip tone="neutral">{formatScopeLabel(language, change.project_id)}</Chip>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <InspectorField label={copy.scope} value={change.project_id ?? COPY[language].platformScope} />
        <InspectorField label={copy.changeType} value={getChangeTypeLabel(language, change.change_type)} />
        <InspectorField label={copy.triggeredByLabel} value={getActorLabel(change, language)} />
        <InspectorField label={copy.agentId} value={change.agent_id} mono />
        <InspectorField label={copy.time} value={formatRelativeTime(change.created_at, language)} />
        <InspectorField label={copy.changeId} value={change.change_id} mono />
      </div>

      <div className="space-y-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {copy.nextAction}
          </p>
          <h3 className="mt-1 text-base font-semibold text-[var(--text-primary)]">{copy.reviewInContext}</h3>
        </div>
        <div className="grid gap-3">
          <ActionCard
            badge={copy.review}
            title={getQueenRunHref(change) ? copy.openChangeDetail : copy.openRelatedProject}
            description={getQueenRunHref(change) ? copy.reviewRunDescription : copy.reviewProjectDescription}
            href={getPrimaryActionHref(change)}
          />
          <ActionCard
            badge={change.related_trace_id ? copy.trace : copy.audit}
            title={copy.traceLinkedActivity}
            description={copy.traceDescription}
            href={getSecondaryActionHref(change)}
          />
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{copy.diffPayload}</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {copy.diffDescription}
            </p>
          </div>
          {change.diff_content ? (
            <Chip tone="neutral">{change.diff_content.split("\n").length} {copy.lines}</Chip>
          ) : null}
        </div>
        {change.diff_content ? (
          <div className="overflow-hidden rounded-[1.25rem] border border-[color:rgba(255,255,255,0.08)] bg-[var(--text-primary)]">
            <div className="border-b border-[color:rgba(255,255,255,0.08)] px-3 py-2 text-[11px] font-medium tracking-[0.04em] text-slate-300 sm:px-4">
              {copy.wrappedNotice}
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
            title={copy.noDiffTitle}
            description={copy.noDiffDescription}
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
  const { language } = useDashboardLanguage();
  const copy = COPY[language];

  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <span className="inline-flex rounded-full bg-[var(--surface-panel)] px-2.5 py-1 text-[11px] font-semibold text-[var(--text-secondary)]">
        {badge}
      </span>
      <h4 className="mt-3 text-sm font-semibold text-[var(--text-primary)]">{title}</h4>
      <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{description}</p>
      <div className="mt-3">
        <ActionLink href={href} variant="subtle">
          {copy.open}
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
  return COPY[language].changeTypes[changeType];
}

export function getActorLabel(change: ChangeRecord, language: DashboardLanguageCode) {
  return change.agent_id === QUEEN_AGENT_ID ? COPY[language].triggeredBy.queen : COPY[language].triggeredBy[change.triggered_by];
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
    ? COPY[language].projectScope.replace("{projectId}", projectId)
    : COPY[language].platformScope;
}

function getInspectorDescriptionCopy(description: string | null, language: DashboardLanguageCode) {
  const fallback = COPY[language].noDescription;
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
