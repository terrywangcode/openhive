import { Chip } from "@/components/ui/chip";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import type { ChangeRecord } from "@/types/api";

type JsonObject = Record<string, unknown>;

type OperationalActionMetadata = {
  finding: {
    type: string;
    title: string;
    summary: string;
    severity: "low" | "medium" | "high";
    subject: { kind: string; label: string };
    confidence: number;
  };
  evidencePacket: {
    sourceSignalIds: Array<string | number>;
    refs: Array<{ refType: string; refId: string; label: string }>;
    excerpts: Array<{ text: string; sender?: string | null; timestamp?: string | null }>;
    whyItMatters: string;
  };
  proposedAction: {
    type: string;
    title: string;
    summary: string;
    target: { system: string; label: string };
    requiresApproval: boolean;
  };
  display: {
    inboxTitle: string;
    subjectLabel: string;
    actionLabel: string;
  };
  application: {
    type: string;
    action: string;
    path: string;
    status?: string | null;
    affectedPaths: string[];
    errorDetail?: string | null;
  };
};

type OperationalActionParseResult =
  | { isValid: true; metadata: OperationalActionMetadata }
  | { isValid: false; reason: string };

const SEVERITY_TONES: Record<OperationalActionMetadata["finding"]["severity"], "info" | "warning" | "danger"> = {
  low: "info",
  medium: "warning",
  high: "danger",
};

export function OperationalActionCard({ change }: { change: ChangeRecord }) {
  const { t } = useDashboardLanguage();
  const parsed = parseOperationalActionMetadata(change.proposal_metadata);

  if (!parsed.isValid) {
    return (
      <div className="border-t border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
        <div className="rounded-[1rem] border border-[var(--warning-border)] bg-[var(--warning-surface)] px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--warning-primary)]">
            {t("projectCommon.operationalAction.fallbackTitle")}
          </p>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
            {t("projectCommon.operationalAction.fallbackDescription")}
          </p>
          <p className="mt-2 text-xs text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
            {parsed.reason}
          </p>
        </div>
      </div>
    );
  }

  const metadata = parsed.metadata;
  const applicationPaths = metadata.application.affectedPaths.length > 0
    ? metadata.application.affectedPaths
    : [metadata.application.path];

  return (
    <div className="space-y-3 border-t border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {metadata.display.inboxTitle}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">{metadata.finding.title}</h3>
            <Chip tone={SEVERITY_TONES[metadata.finding.severity]}>{metadata.finding.severity}</Chip>
            <Chip tone="neutral">
              {t("projectCommon.operationalAction.confidence", { confidence: Math.round(metadata.finding.confidence * 100) })}
            </Chip>
          </div>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{metadata.finding.summary}</p>
        </div>
        <div className="min-w-[11rem] rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--text-tertiary)]">
            {metadata.display.subjectLabel}
          </p>
          <p className="mt-1 text-sm font-medium text-[var(--text-primary)]">{metadata.finding.subject.label}</p>
        </div>
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(15rem,0.55fr)]">
        <section className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
          <p className="text-xs font-semibold text-[var(--text-primary)]">
            {t("projectCommon.operationalAction.evidencePacket")}
          </p>
          <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">{metadata.evidencePacket.whyItMatters}</p>
          {metadata.evidencePacket.excerpts.length > 0 ? (
            <div className="mt-3 space-y-2">
              {metadata.evidencePacket.excerpts.map((excerpt, index) => (
                <blockquote key={`${excerpt.text}-${index}`} className="rounded-[0.85rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-2 text-sm leading-6 text-[var(--text-secondary)]">
                  &ldquo;{excerpt.text}&rdquo;
                  {excerpt.sender ? <span className="mt-1 block text-xs text-[var(--text-tertiary)]">{excerpt.sender}</span> : null}
                </blockquote>
              ))}
            </div>
          ) : null}
          {metadata.evidencePacket.refs.length > 0 ? (
            <div className="mt-3 flex flex-wrap gap-2">
              {metadata.evidencePacket.refs.map((ref) => (
                <Chip key={`${ref.refType}-${ref.refId}`} tone="neutral">{ref.label}</Chip>
              ))}
            </div>
          ) : null}
        </section>

        <section className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
          <p className="text-xs font-semibold text-[var(--text-primary)]">{metadata.display.actionLabel}</p>
          <p className="mt-2 text-sm font-medium text-[var(--text-primary)]">{metadata.proposedAction.title}</p>
          <p className="mt-1 text-sm leading-6 text-[var(--text-secondary)]">{metadata.proposedAction.summary}</p>
          <div className="mt-3 space-y-1 text-xs text-[var(--text-tertiary)] [overflow-wrap:anywhere]">
            <p>{t("projectCommon.operationalAction.target", { target: metadata.proposedAction.target.label })}</p>
            <p>{t("projectCommon.operationalAction.applicationPath", { path: applicationPaths.join(", ") })}</p>
            {metadata.application.status ? <p>{t("projectCommon.operationalAction.applicationStatus", { status: metadata.application.status })}</p> : null}
            {metadata.application.errorDetail ? <p className="text-[var(--danger-primary)]">{metadata.application.errorDetail}</p> : null}
          </div>
        </section>
      </div>
    </div>
  );
}

export function parseOperationalActionMetadata(input: unknown): OperationalActionParseResult {
  const root = asObject(input);
  if (!root) return { isValid: false, reason: "proposal metadata is not an object" };
  if (root.proposal_schema !== "operational_action.v1") {
    return { isValid: false, reason: "proposal_schema is not operational_action.v1" };
  }
  const finding = asObject(root.finding);
  const evidence = asObject(root.evidence_packet);
  const proposedAction = asObject(root.proposed_action);
  const application = asObject(root.application);
  if (!finding || !evidence || !proposedAction || !application) {
    return { isValid: false, reason: "required operational action sections are missing" };
  }
  const severity = asSeverity(finding.severity);
  const title = asNonEmptyString(finding.title);
  const summary = asNonEmptyString(finding.summary);
  const type = asNonEmptyString(finding.type);
  const confidence = typeof finding.confidence === "number" ? finding.confidence : null;
  const subjectObject = asObject(finding.subject);
  const subjectLabel = asNonEmptyString(subjectObject?.label);
  if (!severity || !title || !summary || !type || confidence === null || confidence < 0 || confidence > 1 || !subjectLabel) {
    return { isValid: false, reason: "finding section is malformed" };
  }
  const refs = asArray(evidence.refs).map(parseEvidenceRef).filter((item): item is OperationalActionMetadata["evidencePacket"]["refs"][number] => item !== null);
  const excerpts = asArray(evidence.excerpts).map(parseEvidenceExcerpt).filter((item): item is OperationalActionMetadata["evidencePacket"]["excerpts"][number] => item !== null);
  const whyItMatters = asNonEmptyString(evidence.why_it_matters);
  if (!whyItMatters || (refs.length === 0 && excerpts.length === 0)) {
    return { isValid: false, reason: "evidence packet is malformed" };
  }
  const actionTitle = asNonEmptyString(proposedAction.title);
  const actionSummary = asNonEmptyString(proposedAction.summary);
  const actionType = asNonEmptyString(proposedAction.type);
  const targetObject = asObject(proposedAction.target);
  if (!actionTitle || !actionSummary || !actionType) {
    return { isValid: false, reason: "proposed action section is malformed" };
  }
  const display = asObject(root.display) ?? {};
  const appPath = asNonEmptyString(application.path);
  if (application.type !== "business_action" || !appPath) {
    return { isValid: false, reason: "application section is malformed" };
  }

  return {
    isValid: true,
    metadata: {
      finding: {
        type,
        title,
        summary,
        severity,
        subject: {
          kind: asNonEmptyString(subjectObject?.kind) ?? "generic",
          label: subjectLabel,
        },
        confidence,
      },
      evidencePacket: {
        sourceSignalIds: asArray(evidence.source_signal_ids).filter((item): item is string | number => typeof item === "string" || typeof item === "number"),
        refs,
        excerpts,
        whyItMatters,
      },
      proposedAction: {
        type: actionType,
        title: actionTitle,
        summary: actionSummary,
        target: {
          system: asNonEmptyString(targetObject?.system) ?? "openhive",
          label: asNonEmptyString(targetObject?.label) ?? "Project workspace",
        },
        requiresApproval: proposedAction.requires_approval !== false,
      },
      display: {
        inboxTitle: asNonEmptyString(display.inbox_title) ?? "Exceptions Inbox",
        subjectLabel: asNonEmptyString(display.subject_label) ?? "Subject",
        actionLabel: asNonEmptyString(display.action_label) ?? "Proposed action",
      },
      application: {
        type: "business_action",
        action: asNonEmptyString(application.action) ?? "record_approved_action",
        path: appPath,
        status: asNonEmptyString(application.status),
        affectedPaths: asArray(application.affected_paths).filter((item): item is string => typeof item === "string"),
        errorDetail: asNonEmptyString(application.error_detail),
      },
    },
  };
}

function parseEvidenceRef(input: unknown): OperationalActionMetadata["evidencePacket"]["refs"][number] | null {
  const value = asObject(input);
  const refType = asNonEmptyString(value?.ref_type);
  const refId = asNonEmptyString(value?.ref_id);
  const label = asNonEmptyString(value?.label);
  return value && refType && refId && label ? { refType, refId, label } : null;
}

function parseEvidenceExcerpt(input: unknown): OperationalActionMetadata["evidencePacket"]["excerpts"][number] | null {
  const value = asObject(input);
  const text = asNonEmptyString(value?.text);
  if (!value || !text) return null;
  return {
    text,
    sender: asNonEmptyString(value.sender),
    timestamp: asNonEmptyString(value.timestamp),
  };
}

function asObject(input: unknown): JsonObject | null {
  return input !== null && typeof input === "object" && !Array.isArray(input) ? input as JsonObject : null;
}

function asArray(input: unknown): unknown[] {
  return Array.isArray(input) ? input : [];
}

function asNonEmptyString(input: unknown): string | null {
  return typeof input === "string" && input.trim() ? input.trim() : null;
}

function asSeverity(input: unknown): OperationalActionMetadata["finding"]["severity"] | null {
  return input === "low" || input === "medium" || input === "high" ? input : null;
}
