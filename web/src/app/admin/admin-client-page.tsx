"use client";

import { type ReactNode, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RunDetailPanel } from "@/components/run-detail";
import { ActionLink } from "@/components/ui/action-link";
import { Button } from "@/components/ui/button";
import { CheckboxCard } from "@/components/ui/checkbox-card";
import { Chip } from "@/components/ui/chip";
import { DataCellText, DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { MetricCard } from "@/components/ui/metric-card";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { SearchField } from "@/components/ui/search-field";
import { SelectField } from "@/components/ui/select-field";
import { StatusBadge } from "@/components/ui/status-badge";
import { Surface } from "@/components/ui/surface";
import { TablePagination } from "@/components/ui/table-pagination";
import { TableToolbar } from "@/components/ui/table-toolbar";
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { TextField } from "@/components/ui/text-field";
import { Tooltip } from "@/components/ui/tooltip";
import { IconButton } from "@/components/ui/icon-button";
import {
  buildOverrideOptionsWithTranslator,
  buildProfileOptionsWithTranslator,
  summarizeProfileWithTranslator,
} from "@/lib/ai-settings";
import { adminApi, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDashboardDate, formatDashboardDateTime, formatDashboardNumber, formatDashboardRelativeTargetTime } from "@/lib/dashboard-format";
import { useDashboardLanguage } from "@/lib/dashboard-language-provider";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type {
  AIModelCatalogEntry,
  AIProviderCatalogUpdateRequest,
  AIProviderEntry,
  AddUserRequest,
  ArchiveOrphanedProjectsResponse,
  ArchivedOrphanedProjectResult,
  SkippedOrphanedProjectResult,
  AgentRunDetail,
  AgentRunListItem,
  OrphanedProjectInfo,
  AuthorizedUser,
  InviteCodeInfo,
  PlatformSkillCatalogItem,
  PlatformSkillGrantInfo,
  PlatformSkillUserGrantMatrix,
  PlatformSkillUserPolicyUpdateRequest,
  PlatformAISettings,
  QueenMonitorStatus,
  ReissueActivationResponse,
  UpdateUserStatusRequest,
} from "@/types/api";

const EMPTY_RUNS: AgentRunListItem[] = [];
const USERS_PAGE_SIZE = 10;
type ActivationMode = NonNullable<AddUserRequest["activation_mode"]>;
type ReactivationMode = Extract<UpdateUserStatusRequest["status"], "active" | "pending_activation">;

export type ArchiveMaintenanceNoticeState = {
  archivedProjects: ArchivedOrphanedProjectResult[];
  skippedProjects: SkippedOrphanedProjectResult[];
  auditChangeId: string | null;
  auditAgentId: string | null;
};

export function normalizeArchiveMaintenanceNotice(
  result: ArchiveOrphanedProjectsResponse,
): ArchiveMaintenanceNoticeState {
  const archivedProjects = result.archived_projects ?? (result.archived_project_ids ?? []).map((projectId) => ({
    project_id: projectId,
    project_name: projectId,
  } satisfies ArchivedOrphanedProjectResult));
  const skippedProjects = result.skipped_projects ?? (result.skipped_project_ids ?? []).map((projectId) => ({
    project_id: projectId,
    project_name: null,
    reason: "not_currently_orphaned",
    message: "Project was skipped because it no longer matches the orphaned-runtime archive request.",
  } satisfies SkippedOrphanedProjectResult));

  return {
    archivedProjects,
    skippedProjects,
    auditChangeId: result.audit_change_id ?? null,
    auditAgentId: result.audit_agent_id ?? null,
  };
}

export function buildArchiveAuditHref(notice: Pick<ArchiveMaintenanceNoticeState, "auditAgentId" | "auditChangeId">): string | null {
  if (!notice.auditAgentId) {
    return null;
  }
  const params = new URLSearchParams({ scope: "platform", agent: notice.auditAgentId });
  if (notice.auditChangeId) {
    params.set("changeId", notice.auditChangeId);
  }
  return `/audit?${params.toString()}`;
}

type AdminModuleCard = {
  href: string;
  title: string;
  description: string;
};

function AdminLoadingState() {
  const { t } = useDashboardLanguage();

  return (
    <div className="flex min-h-64 items-center justify-center">
      <div className="text-[var(--text-secondary)]">{t("admin.page.loading")}</div>
    </div>
  );
}

function useAdminRouteAccessState() {
  const { user, isLoading } = useAuth();
  const e2eMocks = useE2eMocks();

  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const effectiveLoading = e2eMocks ? false : isLoading;

  return {
    effectiveUser,
    effectiveLoading,
  };
}

function AdminForbiddenState({ currentRole }: { currentRole: "pm" | "admin" }) {
  const { t } = useDashboardLanguage();

  return (
    <div className="space-y-4">
      <EmptyState
        tone="danger"
        title={t("admin.denied.title")}
        description={t("admin.denied.description")}
        actions={(
          <>
            <ActionLink href="/projects" variant="subtle" className="px-3">
              {t("admin.denied.openProjects")}
            </ActionLink>
            <ActionLink href="/settings" variant="subtle" className="px-3">
              {t("admin.denied.openAccount")}
            </ActionLink>
          </>
        )}
      />
      <div className="grid gap-3 md:grid-cols-2">
        <Surface tone="tint" padding="compact" className="space-y-2">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("admin.denied.currentRole")}
          </p>
          <RoleBadge role={currentRole} />
        </Surface>
        <Surface tone="tint" padding="compact" className="space-y-2">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
            {t("admin.denied.requiredRole")}
          </p>
          <RoleBadge role="admin" />
        </Surface>
      </div>
    </div>
  );
}

function AdminModulePageShell({
  testId,
  title,
  subtitle,
  actions,
  children,
}: {
  testId: string;
  title: string;
  subtitle: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { t } = useDashboardLanguage();

  return (
    <div data-testid={testId} className="space-y-6">
      <PageHeader
        kicker={t("app.admin")}
        title={title}
        subtitle={subtitle}
        shellContextVisible
        actionsClassName="w-full justify-between sm:w-auto sm:justify-end"
        actions={actions}
      />
      {children}
    </div>
  );
}

function AdminPageFrame({
  testId,
  title,
  subtitle,
  actions,
  children,
}: {
  testId: string;
  title: string;
  subtitle: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { effectiveUser, effectiveLoading } = useAdminRouteAccessState();

  if (effectiveLoading || !effectiveUser) {
    return <AdminLoadingState />;
  }

  return (
    <AdminModulePageShell
      testId={testId}
      title={title}
      subtitle={subtitle}
      actions={actions}
    >
      {effectiveUser.role === "admin" ? children : <AdminForbiddenState currentRole={effectiveUser.role} />}
    </AdminModulePageShell>
  );
}

function AdminOverviewCard({ href, title, description }: AdminModuleCard) {
  const { t } = useDashboardLanguage();

  return (
    <Surface className="flex h-full flex-col gap-4" padding="compact">
      <div className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--text-primary)]">{title}</h2>
        <p className="text-sm text-[var(--text-secondary)]">{description}</p>
      </div>
      <div className="mt-auto">
        <ActionLink href={href} variant="subtle" className="px-3" aria-label={`${t("admin.page.openModule")}: ${title}`}>
          {t("admin.page.openModule")}
        </ActionLink>
      </div>
    </Surface>
  );
}

function AdminOverviewContent() {
  const { t } = useDashboardLanguage();
  const cards: AdminModuleCard[] = [
    {
      href: "/admin/access",
      title: t("route.adminAccess"),
      description: t("route.adminAccessSubtitle"),
    },
    {
      href: "/admin/platform",
      title: t("route.adminPlatform"),
      description: t("route.adminPlatformSubtitle"),
    },
    {
      href: "/admin/ai",
      title: t("route.adminAi"),
      description: t("route.adminAiSubtitle"),
    },
    {
      href: "/admin/skill-governance",
      title: t("route.adminSkillGovernance"),
      description: t("route.adminSkillGovernanceSubtitle"),
    },
  ];

  return (
    <AdminModulePageShell
      testId="admin-overview-page"
      title={t("admin.page.title")}
      subtitle={t("admin.page.subtitle")}
      actions={(
        <ActionLink href="/audit?scope=platform" variant="subtle" className="px-3">
          {t("admin.page.platformAudit")}
        </ActionLink>
      )}
    >
      <Surface tone="tint" className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <h2 className="text-base font-semibold text-[var(--text-primary)]">{t("settings.account")}</h2>
          <p className="text-sm text-[var(--text-secondary)]">{t("admin.page.accountBoundary")}</p>
        </div>
        <ActionLink href="/settings" variant="subtle" className="px-3">
          {t("admin.page.openAccount")}
        </ActionLink>
      </Surface>

      <div className="grid gap-4 xl:grid-cols-3">
        {cards.map((card) => (
          <AdminOverviewCard
            key={card.href}
            href={card.href}
            title={card.title}
            description={card.description}
          />
        ))}
      </div>
    </AdminModulePageShell>
  );
}

export default function AdminPage() {
  const { t } = useDashboardLanguage();
  const searchParams = useSearchParams();
  const queenRunParam = searchParams.get("queenRun");
  const { effectiveUser, effectiveLoading } = useAdminRouteAccessState();

  if (queenRunParam) {
    return <AdminPlatformPage />;
  }

  if (effectiveLoading || !effectiveUser) {
    return <AdminLoadingState />;
  }

  if (effectiveUser.role !== "admin") {
    return (
      <AdminModulePageShell
        testId="admin-overview-page"
        title={t("admin.page.title")}
        subtitle={t("admin.page.subtitle")}
      >
        <AdminForbiddenState currentRole={effectiveUser.role} />
      </AdminModulePageShell>
    );
  }

  return <AdminOverviewContent />;
}

export function AdminAccessPage() {
  const { t } = useDashboardLanguage();

  return (
    <AdminPageFrame
      testId="admin-access-page"
      title={t("route.adminAccess")}
      subtitle={t("route.adminAccessSubtitle")}
    >
      <UsersSection />
      <InviteCodesSection />
    </AdminPageFrame>
  );
}

export function AdminPlatformPage() {
  const { t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const [isRefreshing, setIsRefreshing] = useState(false);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    try {
      await queryClient.invalidateQueries({ queryKey: ["admin"] });
    } finally {
      setIsRefreshing(false);
    }
  };

  return (
    <AdminPageFrame
      testId="admin-platform-page"
      title={t("route.adminPlatform")}
      subtitle={t("route.adminPlatformSubtitle")}
      actions={(
        <>
          <ActionLink href="/audit?scope=platform" variant="subtle" className="px-3">
            {t("admin.page.platformAudit")}
          </ActionLink>
          <Button size="sm" onClick={() => void handleRefresh()} disabled={isRefreshing}>
            {isRefreshing ? t("admin.page.refreshing") : t("admin.page.refresh")}
          </Button>
        </>
      )}
    >
      <QueenMonitorSection />
      <OrphanedProjectsSection />
    </AdminPageFrame>
  );
}

export function AdminAiPage() {
  const { t } = useDashboardLanguage();

  return (
    <AdminPageFrame
      testId="admin-ai-page"
      title={t("route.adminAi")}
      subtitle={t("route.adminAiSubtitle")}
    >
      <PlatformAiSettingsSection />
      <ProviderCatalogSection />
    </AdminPageFrame>
  );
}

export function AdminSkillGovernancePage() {
  const { t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const [selectedUsername, setSelectedUsername] = useState<string>("");
  const [pmUserSearch, setPmUserSearch] = useState("");
  const [draftPolicy, setDraftPolicy] = useState<{
    username: string;
    installGrants: PlatformSkillUserGrantMatrix;
  } | null>(null);

  const usersQuery = useQuery({
    queryKey: ["admin", "skill-governance", "users"],
    queryFn: () => adminApi.listUsers(),
  });
  const pmUsers = (usersQuery.data ?? []).filter((user) => user.role === "pm");
  const effectiveUsername = selectedUsername || pmUsers[0]?.username || "";
  const selectedUser = pmUsers.find((user) => user.username === effectiveUsername) ?? pmUsers[0] ?? null;

  const policyQuery = useQuery({
    queryKey: ["admin", "skill-governance", "user", effectiveUsername],
    queryFn: () => adminApi.getSkillUserPolicy(effectiveUsername),
    enabled: effectiveUsername.length > 0,
  });

  const basePolicy = policyQuery.data?.install_grants ?? null;
  const activePolicy = draftPolicy?.username === effectiveUsername
    ? draftPolicy.installGrants
    : basePolicy;
  const isDirty = activePolicy !== null
    && basePolicy !== null
    && JSON.stringify(activePolicy) !== JSON.stringify(basePolicy);

  const saveMutation = useMutation({
    mutationFn: (payload: PlatformSkillUserPolicyUpdateRequest) =>
      adminApi.updateSkillUserPolicy(effectiveUsername, payload),
    onSuccess: async (data) => {
      setDraftPolicy({ username: data.operator_user_id, installGrants: data.install_grants });
      await queryClient.invalidateQueries({ queryKey: ["admin", "skill-governance", "user", data.operator_user_id] });
    },
  });

  const updateGrant = (
    targetRole: "keeper" | "scout",
    updater: (grant: PlatformSkillGrantInfo) => PlatformSkillGrantInfo,
  ) => {
    if (!basePolicy) {
      return;
    }
    setDraftPolicy((current) => {
      const next = clonePlatformSkillUserGrantMatrix(
        current?.username === effectiveUsername ? current.installGrants : basePolicy,
      );
      next[targetRole] = normalizePlatformSkillGrant(updater(next[targetRole]));
      return { username: effectiveUsername, installGrants: next };
    });
  };

  const catalog = policyQuery.data?.catalog ?? {};
  const keeperCatalog = catalog.keeper ?? [];
  const scoutCatalog = catalog.scout ?? [];

  return (
    <AdminPageFrame
      testId="admin-skill-governance-page"
      title={t("route.adminSkillGovernance")}
      subtitle={t("route.adminSkillGovernanceSubtitle")}
      actions={<ActionLink href="/audit?scope=platform" variant="subtle" className="px-3">{t("admin.page.platformAudit")}</ActionLink>}
    >
      <Surface tone="tint" padding="compact" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("admin.skillGovernance.kicker")}
            </p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">
              {t("admin.skillGovernance.selectorTitle")}
            </h2>
            <p className="mt-1 max-w-3xl text-sm text-[var(--text-secondary)]">
              {t("admin.skillGovernance.selectorDescription")}
            </p>
          </div>
          <Chip tone="warning">{t("projectSettings.skills.auditLogged")}</Chip>
        </div>

        {usersQuery.isPending ? (
          <div className="py-8 text-sm text-[var(--text-secondary)]">{t("admin.skillGovernance.loadingUsers")}</div>
        ) : usersQuery.error ? (
          <Notice tone="danger">
            {usersQuery.error instanceof ApiError ? usersQuery.error.message : t("admin.skillGovernance.loadUsersFailed")}
          </Notice>
        ) : pmUsers.length === 0 ? (
          <EmptyState
            title={t("admin.skillGovernance.emptyTitle")}
            description={t("admin.skillGovernance.emptyDescription")}
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-[minmax(16rem,1fr)_auto] md:items-start">
            <PmUserSearchPicker
              users={pmUsers}
              selectedUsername={effectiveUsername}
              searchQuery={pmUserSearch}
              onSearchChange={setPmUserSearch}
              onSelect={(username) => {
                setSelectedUsername(username);
                setDraftPolicy(null);
              }}
              helperText={selectedUser
                ? t("admin.skillGovernance.pmUserHelper", { username: selectedUser.username })
                : undefined}
            />
            {activePolicy ? (
              <Button
                variant={isDirty ? "primary" : "secondary"}
                disabled={!isDirty || saveMutation.isPending}
                onClick={() => saveMutation.mutate({ install_grants: activePolicy })}
              >
                {saveMutation.isPending ? t("projectSettings.skills.saving") : t("projectSettings.skills.save")}
              </Button>
            ) : null}
          </div>
        )}
      </Surface>

      {saveMutation.error instanceof ApiError ? (
        <Notice tone="danger">{saveMutation.error.message}</Notice>
      ) : null}

      {effectiveUsername.length > 0 ? (
        policyQuery.isPending ? (
          <Surface className="py-10 text-center text-sm text-[var(--text-secondary)]">
            {t("admin.skillGovernance.loadingPolicy")}
          </Surface>
        ) : policyQuery.error ? (
          <EmptyState
            title={t("admin.skillGovernance.loadPolicyFailedTitle")}
            description={policyQuery.error instanceof ApiError ? policyQuery.error.message : t("admin.skillGovernance.loadPolicyFailedDescription")}
            tone="danger"
          />
        ) : activePolicy ? (
          <Surface id="admin-skill-governance-policy" className="space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">
                  {t("admin.skillGovernance.policyTitle")}
                </h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("admin.skillGovernance.policyDescription", { username: effectiveUsername })}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone={isDirty ? "warning" : "neutral"}>
                  {isDirty ? t("admin.skillGovernance.unsaved") : t("admin.skillGovernance.saved")}
                </Chip>
                <ActionLink href="/projects" variant="subtle" className="px-3">
                  {t("admin.skillGovernance.openProjects")}
                </ActionLink>
              </div>
            </div>

            <div className="grid gap-4 xl:grid-cols-2">
              <AdminSkillGrantCard
                targetRole="keeper"
                grant={activePolicy.keeper}
                options={keeperCatalog}
                onToggleAllowAny={(checked) =>
                  updateGrant("keeper", (grant) => ({ ...grant, allow_any: checked }))
                }
                onToggleAllowOverride={(checked) =>
                  updateGrant("keeper", (grant) => ({ ...grant, allow_override: checked }))
                }
                onToggleSkill={(skillName) =>
                  updateGrant("keeper", (grant) => togglePlatformSkillGrantSkill(grant, skillName))
                }
              />
              <AdminSkillGrantCard
                targetRole="scout"
                grant={activePolicy.scout}
                options={scoutCatalog}
                onToggleAllowAny={(checked) =>
                  updateGrant("scout", (grant) => ({ ...grant, allow_any: checked }))
                }
                onToggleAllowOverride={(checked) =>
                  updateGrant("scout", (grant) => ({ ...grant, allow_override: checked }))
                }
                onToggleSkill={(skillName) =>
                  updateGrant("scout", (grant) => togglePlatformSkillGrantSkill(grant, skillName))
                }
              />
            </div>
          </Surface>
        ) : null
      ) : null}
    </AdminPageFrame>
  );
}

function PmUserSearchPicker({
  users,
  selectedUsername,
  searchQuery,
  helperText,
  onSearchChange,
  onSelect,
}: {
  users: AuthorizedUser[];
  selectedUsername: string;
  searchQuery: string;
  helperText?: string;
  onSearchChange: (value: string) => void;
  onSelect: (username: string) => void;
}) {
  const { t } = useDashboardLanguage();
  const filteredUsers = filterPmUsers(users, searchQuery);
  const visibleUsers = filteredUsers.slice(0, 8);
  const hiddenCount = Math.max(filteredUsers.length - visibleUsers.length, 0);

  return (
    <div className="space-y-2">
      <SearchField
        label={t("admin.skillGovernance.pmUserSearch")}
        value={searchQuery}
        onChange={(event) => onSearchChange(event.target.value)}
        placeholder={t("admin.skillGovernance.pmUserSearchPlaceholder")}
      />
      {helperText ? <p className="text-xs text-[var(--text-tertiary)]">{helperText}</p> : null}
      <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-2">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
          <span>{t("admin.skillGovernance.pmUserResults")}</span>
          <span>{t("admin.skillGovernance.pmUserResultCount", { count: filteredUsers.length })}</span>
        </div>
        {visibleUsers.length > 0 ? (
          <div className="max-h-72 space-y-1 overflow-y-auto pr-1">
            {visibleUsers.map((user) => {
              const selected = user.username === selectedUsername;
              return (
                <button
                  key={user.username}
                  type="button"
                  onClick={() => onSelect(user.username)}
                  className={[
                    "flex w-full items-start justify-between gap-3 rounded-[0.85rem] border px-3 py-2.5 text-left transition",
                    selected
                      ? "border-[var(--border-strong)] bg-[var(--surface-panel-muted)]"
                      : "border-transparent hover:border-[var(--border-subtle)] hover:bg-[var(--surface-panel-muted)]",
                  ].join(" ")}
                  aria-pressed={selected}
                >
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-semibold text-[var(--text-primary)]">
                      {user.username}
                    </span>
                    <span className="mt-1 block truncate text-xs text-[var(--text-tertiary)]">
                      {[user.name, user.feishu_user_id].filter(Boolean).join(" · ") || t("admin.skillGovernance.pmUserNoProfile")}
                    </span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2">
                    <Chip tone={user.status === "active" ? "success" : "neutral"}>{user.status ?? "active"}</Chip>
                    {selected ? <Chip tone="accent">{t("admin.skillGovernance.pmUserSelected")}</Chip> : null}
                  </span>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="rounded-[0.85rem] bg-[var(--surface-panel-muted)] px-3 py-4 text-sm text-[var(--text-secondary)]">
            {t("admin.skillGovernance.pmUserNoResults")}
          </div>
        )}
        {hiddenCount > 0 ? (
          <p className="mt-2 px-1 text-xs text-[var(--text-tertiary)]">
            {t("admin.skillGovernance.pmUserMoreResults", { count: hiddenCount })}
          </p>
        ) : null}
      </div>
    </div>
  );
}

function filterPmUsers(users: AuthorizedUser[], query: string): AuthorizedUser[] {
  const normalizedQuery = normalizeSearchText(query);
  if (!normalizedQuery) {
    return users;
  }
  return users.filter((user) => {
    const haystack = normalizeSearchText([
      user.username,
      user.name ?? "",
      user.feishu_user_id ?? "",
      user.status ?? "",
    ].join(" "));
    return haystack.includes(normalizedQuery) || isSubsequence(normalizedQuery, haystack);
  });
}

function normalizeSearchText(value: string): string {
  return value.trim().toLowerCase().replace(/[\s._@-]+/g, "");
}

function isSubsequence(needle: string, haystack: string): boolean {
  if (!needle) {
    return true;
  }
  let needleIndex = 0;
  for (const char of haystack) {
    if (char === needle[needleIndex]) {
      needleIndex += 1;
      if (needleIndex === needle.length) {
        return true;
      }
    }
  }
  return false;
}

function AdminSkillGrantCard({
  targetRole,
  grant,
  options,
  onToggleAllowAny,
  onToggleAllowOverride,
  onToggleSkill,
}: {
  targetRole: "keeper" | "scout";
  grant: PlatformSkillGrantInfo;
  options: PlatformSkillCatalogItem[];
  onToggleAllowAny: (checked: boolean) => void;
  onToggleAllowOverride: (checked: boolean) => void;
  onToggleSkill: (skillName: string) => void;
}) {
  const { t } = useDashboardLanguage();
  const allowedSkills = grant.allowed_skills ?? [];
  const optionNames = new Set(options.map((item) => item.skill_name));
  const unlistedAllowedSkills = allowedSkills.filter((skillName) => !optionNames.has(skillName));

  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] p-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="text-base font-semibold text-[var(--text-primary)]">
            {t(`projectSettings.skills.target.${targetRole}` as const)}
          </h3>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t("admin.skillGovernance.targetDescription", { target: t(`projectSettings.skills.target.${targetRole}` as const) })}
          </p>
        </div>
        <Chip tone={grant.allow_any ? "accent" : allowedSkills.length > 0 ? "neutral" : "warning"}>
          {grant.allow_any
            ? t("projectSettings.skills.anyCompatible")
            : t("projectSettings.skills.catalogCount", { count: allowedSkills.length })}
        </Chip>
      </div>

      <div className="mt-4 space-y-3">
        <CheckboxCard
          checked={grant.allow_any}
          onChange={(event) => onToggleAllowAny(event.target.checked)}
          className="rounded-[0.9rem] px-3 py-2.5"
        >
          <>
            <div className="text-sm font-medium text-[var(--text-primary)]">{t("projectSettings.skills.allowAny")}</div>
            <div className="mt-1 text-xs leading-5 text-[var(--text-tertiary)]">
              {t("projectSettings.skills.allowAnyHelper", { target: t(`projectSettings.skills.target.${targetRole}` as const) })}
            </div>
          </>
        </CheckboxCard>

        <CheckboxCard
          checked={grant.allow_override}
          onChange={(event) => onToggleAllowOverride(event.target.checked)}
          className="rounded-[0.9rem] px-3 py-2.5"
        >
          <>
            <div className="text-sm font-medium text-[var(--text-primary)]">{t("projectSettings.skills.allowOverride")}</div>
            <div className="mt-1 text-xs leading-5 text-[var(--text-tertiary)]">
              {t("projectSettings.skills.allowOverrideHelper")}
            </div>
          </>
        </CheckboxCard>

        {grant.allow_any ? (
          <p className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-xs leading-5 text-[var(--text-secondary)]">
            {t("projectSettings.skills.anyCompatibleDetail", { target: t(`projectSettings.skills.target.${targetRole}` as const) })}
          </p>
        ) : options.length > 0 ? (
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("projectSettings.skills.allowedSkills")}
            </div>
            {options.map((item) => {
              const checked = allowedSkills.includes(item.skill_name);
              return (
                <CheckboxCard
                  key={`${targetRole}-${item.skill_name}`}
                  checked={checked}
                  onChange={() => onToggleSkill(item.skill_name)}
                  className="rounded-[0.9rem] px-3 py-2.5"
                >
                  <>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-[var(--text-primary)]">{item.skill_name}</span>
                      <Chip tone="neutral">{item.version}</Chip>
                    </div>
                    <div className="mt-1 text-xs leading-5 text-[var(--text-tertiary)]">{item.description}</div>
                  </>
                </CheckboxCard>
              );
            })}
          </div>
        ) : (
          <p className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2 text-xs leading-5 text-[var(--text-secondary)]">
            {t("projectSettings.skills.catalogEmpty")}
          </p>
        )}

        {unlistedAllowedSkills.length > 0 ? (
          <div className="rounded-[0.9rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-2">
            <div className="text-xs font-semibold text-[var(--text-secondary)]">
              {t("admin.skillGovernance.unlistedAllowed")}
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              {unlistedAllowedSkills.map((skillName) => (
                <Chip key={`${targetRole}-${skillName}`} tone="warning">{skillName}</Chip>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function clonePlatformSkillUserGrantMatrix(matrix: PlatformSkillUserGrantMatrix): PlatformSkillUserGrantMatrix {
  return {
    keeper: normalizePlatformSkillGrant(matrix.keeper),
    scout: normalizePlatformSkillGrant(matrix.scout),
  };
}

function normalizePlatformSkillGrant(grant: PlatformSkillGrantInfo): PlatformSkillGrantInfo {
  const seen = new Set<string>();
  const allowedSkills = (grant.allowed_skills ?? []).filter((item) => {
    const trimmed = item.trim();
    if (!trimmed || seen.has(trimmed)) {
      return false;
    }
    seen.add(trimmed);
    return true;
  });
  return {
    allow_any: grant.allow_any,
    allow_override: grant.allow_override,
    allowed_skills: allowedSkills,
  };
}

function togglePlatformSkillGrantSkill(
  grant: PlatformSkillGrantInfo,
  skillName: string,
): PlatformSkillGrantInfo {
  const allowedSkills = grant.allowed_skills ?? [];
  return {
    ...grant,
    allowed_skills: allowedSkills.includes(skillName)
      ? allowedSkills.filter((item) => item !== skillName)
      : [...allowedSkills, skillName],
  };
}

function OrphanedProjectsSection() {
  const { t, language } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [showConfirm, setShowConfirm] = useState(false);
  const [cleanupNotice, setCleanupNotice] = useState<ArchiveMaintenanceNoticeState | null>(null);

  const orphanedProjectsQuery = useQuery({
    queryKey: ["admin", "orphaned-projects"],
    queryFn: () => adminApi.listOrphanedProjects(),
    enabled: !e2eMocks,
  });

  const orphanedProjects = e2eMocks ? e2eMocks.mockOrphanedProjects : (orphanedProjectsQuery.data ?? []);
  const isPending = e2eMocks ? false : orphanedProjectsQuery.isPending;
  const error = e2eMocks ? null : orphanedProjectsQuery.error;
  const oldestOrphan = orphanedProjects[0] ?? null;

  const archiveMutation = useMutation({
    mutationFn: (projectIds: string[]) => adminApi.archiveOrphanedProjects({ project_ids: projectIds }),
    onSuccess: async (result) => {
      setCleanupNotice(normalizeArchiveMaintenanceNotice(result));
      setShowConfirm(false);
      await queryClient.invalidateQueries({ queryKey: ["admin", "orphaned-projects"] });
    },
  });

  const columns: DataTableColumn<OrphanedProjectInfo>[] = [
    {
      key: "project",
      header: t("admin.maintenance.table.project"),
      width: "w-[28%] min-w-[11rem]",
      renderCell: (project) => (
        <DataCellText
          primary={project.project_name}
          secondary={project.project_id}
          secondaryMono
        />
      ),
    },
    {
      key: "owner",
      header: t("admin.maintenance.table.owner"),
      width: "w-[14%] min-w-[7rem]",
      renderCell: (project) => (
        <DataCellText primary={project.pm_user_id ?? "--"} />
      ),
    },
    {
      key: "config",
      header: t("admin.maintenance.table.config"),
      width: "w-[36%] min-w-[12rem]",
      renderCell: (project) => (
        <DataCellText
          primary={project.config_path}
          primaryMono
        />
      ),
    },
    {
      key: "created",
      header: t("admin.maintenance.table.created"),
      width: "w-[22%] min-w-[8rem]",
      renderCell: (project) => (
        <DataCellText primary={formatTimestamp(language, project.created_at)} />
      ),
    },
  ];

  return (
    <section id="runtime-maintenance" className="space-y-6">
      <Surface tone="tint" padding="compact" className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("admin.maintenance.kicker")}
            </p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("admin.maintenance.title")}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("admin.maintenance.description")}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone={orphanedProjects.length > 0 ? "warning" : "success"}>
              {t("admin.maintenance.summary.count", {
                count: formatDashboardNumber(language, orphanedProjects.length),
              })}
            </Chip>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setShowConfirm(true)}
              disabled={orphanedProjects.length === 0 || archiveMutation.isPending}
            >
              {archiveMutation.isPending ? t("admin.maintenance.archiving") : t("admin.maintenance.archive")}
            </Button>
          </div>
        </div>

        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          <AdminStatCard
            label={t("admin.maintenance.stats.orphaned")}
            value={formatDashboardNumber(language, orphanedProjects.length)}
            tone={orphanedProjects.length > 0 ? "warning" : "success"}
          />
          <AdminStatCard
            label={t("admin.maintenance.stats.oldest")}
            value={oldestOrphan ? formatDashboardDate(language, oldestOrphan.created_at) : "--"}
            tone={oldestOrphan ? "neutral" : "info"}
          />
          <AdminStatCard
            label={t("admin.maintenance.stats.action")}
            value={orphanedProjects.length > 0 ? t("admin.maintenance.stats.actionNeeded") : t("admin.maintenance.stats.actionClear")}
            tone={orphanedProjects.length > 0 ? "warning" : "success"}
          />
        </div>

        {cleanupNotice ? <ArchiveMaintenanceNotice notice={cleanupNotice} /> : null}
        {archiveMutation.error instanceof ApiError ? (
          <Notice tone="danger">{archiveMutation.error.message}</Notice>
        ) : null}

        {isPending ? (
          <div className="py-10 text-sm text-[var(--text-secondary)]">{t("admin.maintenance.loading")}</div>
        ) : error ? (
          <EmptyState
            title={t("admin.maintenance.loadFailedTitle")}
            description={error instanceof ApiError ? error.message : t("admin.maintenance.loadFailedDescription")}
            tone="danger"
          />
        ) : orphanedProjects.length === 0 ? (
          <EmptyState
            title={t("admin.maintenance.emptyTitle")}
            description={t("admin.maintenance.emptyDescription")}
          />
        ) : (
          <>
            <Notice tone="warning">{t("admin.maintenance.warning")}</Notice>
            <div className="md:hidden">
              <OrphanedProjectsMobileList projects={orphanedProjects} />
            </div>
            <div className="hidden md:block">
              <DataTable
                ariaLabel={t("admin.maintenance.ariaLabel")}
                rows={orphanedProjects}
                columns={columns}
                getRowKey={(project) => project.project_id}
              />
            </div>
          </>
        )}
      </Surface>

      {showConfirm ? (
        <Modal
          open
          title={t("admin.maintenance.confirm.title")}
          description={t("admin.maintenance.confirm.description", {
            count: formatDashboardNumber(language, orphanedProjects.length),
          })}
          onClose={() => {
            if (!archiveMutation.isPending) {
              setShowConfirm(false);
            }
          }}
          footer={(
            <>
              <Button
                variant="secondary"
                onClick={() => setShowConfirm(false)}
                disabled={archiveMutation.isPending}
              >
                {t("admin.shared.cancel")}
              </Button>
              <Button
                onClick={() => archiveMutation.mutate(orphanedProjects.map((project) => project.project_id))}
                disabled={archiveMutation.isPending || orphanedProjects.length === 0}
              >
                {archiveMutation.isPending ? t("admin.maintenance.archiving") : t("admin.maintenance.confirm.archive")}
              </Button>
            </>
          )}
        >
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {orphanedProjects.slice(0, 6).map((project) => (
                <Chip key={project.project_id} tone="neutral">{project.project_id}</Chip>
              ))}
              {orphanedProjects.length > 6 ? (
                <Chip tone="neutral">
                  {t("admin.maintenance.confirm.remaining", {
                    count: formatDashboardNumber(language, orphanedProjects.length - 6),
                  })}
                </Chip>
              ) : null}
            </div>
          </div>
        </Modal>
      ) : null}
    </section>
  );
}

function QueenMonitorSection() {
  const { t, language } = useDashboardLanguage();
  const searchParams = useSearchParams();
  const e2eMocks = useE2eMocks();
  const queenRunParam = searchParams.get("queenRun");
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: ["admin", "queen", "status"],
    queryFn: () => adminApi.getQueenStatus(),
    enabled: !e2eMocks,
  });
  const runsQuery = useQuery({
    queryKey: ["admin", "queen", "runs"],
    queryFn: () => adminApi.listQueenRuns(12),
    enabled: !e2eMocks,
  });

  const status = e2eMocks ? e2eMocks.mockQueenStatus : statusQuery.data;
  const runs = e2eMocks ? e2eMocks.mockQueenRuns : (runsQuery.data ?? EMPTY_RUNS);
  const resolvedSelectedRunId = selectedRunId ?? queenRunParam;

  const runDetailQuery = useQuery({
    queryKey: ["admin", "queen", "run-detail", resolvedSelectedRunId],
    queryFn: () => adminApi.getQueenRun(resolvedSelectedRunId as string),
    enabled: !!resolvedSelectedRunId && !e2eMocks,
  });

  const selectedRun: AgentRunDetail | null = e2eMocks
    ? (resolvedSelectedRunId ? e2eMocks.mockQueenRunDetail : null)
    : (runDetailQuery.data ?? null);

  const recentWindowSize = Math.min(12, runs.length || 12);
  const failedOfLastTwelve = status?.failed_runs_last_12 ?? 0;
  const consecutiveHealthyRuns = status?.consecutive_healthy_runs ?? 0;
  const missedRunsLast24h = status?.missed_runs_last_24h ?? 0;

  const runColumns = useMemo<DataTableColumn<AgentRunListItem>[]>(() => [
    {
      key: "started",
      header: t("admin.queen.runs.table.started"),
      width: "w-[24%] min-w-[9.5rem]",
      renderCell: (run) => (
        <DataCellText
          primary={formatTimestamp(language, run.started_at)}
          secondary={run.run_id}
          secondaryMono
        />
      ),
    },
    {
      key: "status",
      header: t("admin.shared.status"),
      width: "w-[14%] min-w-[7rem]",
      renderCell: (run) => <StatusBadge label={formatRunStatusLabel(run.status, t)} tone={runStatusTone(run.status)} />,
    },
    {
      key: "duration",
      header: t("admin.queen.runs.table.duration"),
      width: "w-[12%] min-w-[6rem]",
      renderCell: (run) => <DataCellText primary={formatDuration(run.duration_ms, t)} />,
    },
    {
      key: "usage",
      header: t("admin.queen.runs.table.usage"),
      width: "w-[18%] min-w-[8rem]",
      renderCell: (run) => (
        <DataCellText
          primary={t("admin.queen.runs.usage.llm", { count: formatDashboardNumber(language, run.llm_calls) })}
          secondary={t("admin.queen.runs.usage.tool", { count: formatDashboardNumber(language, run.tool_calls) })}
        />
      ),
    },
    {
      key: "trace",
      header: t("admin.queen.runs.table.trace"),
      width: "w-[32%] min-w-[9rem]",
      renderCell: (run) => (
        <p className="break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
          {run.trace_id ?? "--"}
        </p>
      ),
    },
  ], [language, t]);

  return (
    <section id="queen-monitor" className="space-y-6">
      <Surface tone="tint" padding="compact" className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("admin.queen.kicker")}
            </p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("admin.queen.title")}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t("admin.queen.description")}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {status ? <QueenStatusBadge status={status.current_status} /> : null}
            <ActionLink
              href="/audit?scope=platform&agent=queen%3A__platform__"
              variant="subtle"
              className="px-3"
            >
              {t("admin.queen.openPlatformAudit")}
            </ActionLink>
          </div>
        </div>

        {!status ? (
          statusQuery.isPending ? (
            <div className="py-12 text-center text-sm text-[var(--text-secondary)]">{t("admin.queen.loadingStatus")}</div>
          ) : (
            <EmptyState
              title={t("admin.queen.loadFailedTitle")}
              description={statusQuery.error instanceof ApiError ? statusQuery.error.message : t("admin.queen.loadFailedDescription")}
              tone="danger"
            />
          )
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label={t("admin.queen.metrics.lastHeartbeat")}
                value={formatTimestamp(language, status.last_heartbeat_at)}
                helper={t("admin.queen.metrics.lastHeartbeatHelper")}
              />
              <MetricCard
                label={t("admin.queen.metrics.nextScheduledRun")}
                value={formatTimestamp(language, status.next_scheduled_run_at)}
                helper={status.current_status === "delayed" ? t("admin.queen.metrics.monitorDelayed") : t("admin.queen.metrics.schedulerOnTime")}
                tone={status.current_status === "delayed" ? "warning" : "default"}
              />
              <MetricCard
                label={t("admin.queen.metrics.latestAnomalyWindow")}
                value={t("admin.queen.metrics.latestAnomalyWindowValue", {
                  count: formatDashboardNumber(language, status.anomalies_in_latest_window),
                })}
                helper={t("admin.queen.metrics.recentFailures", {
                  failed: formatDashboardNumber(language, failedOfLastTwelve),
                  window: formatDashboardNumber(language, recentWindowSize),
                })}
                tone={status.anomalies_in_latest_window > 0 || failedOfLastTwelve > 0 ? "warning" : "default"}
              />
              <MetricCard
                label={t("admin.queen.metrics.latestTrace")}
                value={status.latest_trace_id ?? "--"}
                helper={t("admin.queen.metrics.lastDuration", {
                  duration: formatDuration(status.last_duration_ms, t),
                })}
                mono
              />
            </div>

            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
              <AdminStatCard
                label={t("admin.queen.metrics.poolResidency")}
                value={status.loaded_in_pool ? t("admin.queen.metrics.loaded") : t("admin.queen.metrics.notLoaded")}
                tone={status.loaded_in_pool ? "success" : "warning"}
              />
              <AdminStatCard
                label={t("admin.queen.metrics.lastSuccess")}
                value={formatRelativeMinutes(language, status.last_success_at)}
                tone="success"
              />
              <AdminStatCard
                label={t("admin.queen.metrics.consecutiveHealthy")}
                value={t("admin.queen.metrics.runCount", {
                  count: formatDashboardNumber(language, consecutiveHealthyRuns),
                })}
                tone={consecutiveHealthyRuns >= 3 ? "success" : "warning"}
              />
              <AdminStatCard
                label={t("admin.queen.metrics.silentKeepers")}
                value={formatDashboardNumber(language, status.silent_keeper_count)}
                tone={status.silent_keeper_count > 0 ? "warning" : "success"}
              />
              <AdminStatCard
                label={t("admin.queen.metrics.missedRuns24h")}
                value={formatDashboardNumber(language, missedRunsLast24h)}
                tone={missedRunsLast24h > 0 ? "warning" : "success"}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="neutral">{describeQueenSla(status, language, t)}</Chip>
              <Chip tone="neutral">
                {t("admin.queen.recentRunsCount", { count: formatDashboardNumber(language, runs.length) })}
              </Chip>
            </div>

            {status.latest_error_message ? <Notice tone="danger">{status.latest_error_message}</Notice> : null}
          </>
        )}
      </Surface>

      <Surface padding="compact" className="space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
              {t("admin.queen.runs.kicker")}
            </p>
            <h3 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("admin.queen.runs.title")}</h3>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">{t("admin.queen.runs.description")}</p>
          </div>
          <Chip tone="neutral">{t("admin.queen.recentRunsCount", { count: formatDashboardNumber(language, runs.length) })}</Chip>
        </div>
        {runsQuery.isPending && !e2eMocks ? (
          <div className="py-8 text-sm text-[var(--text-secondary)]">{t("admin.queen.runs.loading")}</div>
        ) : runs.length === 0 ? (
          <EmptyState title={t("admin.queen.runs.emptyTitle")} description={t("admin.queen.runs.emptyDescription")} />
        ) : (
          <>
            <div className="md:hidden">
              <QueenRunsMobileList
                runs={runs}
                activeRunId={resolvedSelectedRunId}
                onSelectRun={setSelectedRunId}
              />
            </div>
            <div className="hidden md:block">
              <DataTable
                ariaLabel={t("admin.queen.runs.ariaLabel")}
                columns={runColumns}
                rows={runs}
                getRowKey={(run) => run.run_id}
                onRowClick={(run) => setSelectedRunId(run.run_id)}
                isRowActive={(run) => run.run_id === resolvedSelectedRunId}
                density="compact"
              />
            </div>
          </>
        )}
      </Surface>

      {resolvedSelectedRunId ? (
        <RunDetailPanel
          run={selectedRun}
          selectedRunId={resolvedSelectedRunId}
          onSelectRun={setSelectedRunId}
          runIds={runs.map((run) => run.run_id)}
        />
      ) : null}
    </section>
  );
}

function PlatformAiSettingsSection() {
  const { t, language } = useDashboardLanguage();
  const e2eMocks = useE2eMocks();
  const queryClient = useQueryClient();
  const [isExpanded, setIsExpanded] = useState(false);
  const [draft, setDraft] = useState<PlatformAISettings | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);

  const settingsQuery = useQuery({
    queryKey: ["admin", "ai-settings"],
    queryFn: () => adminApi.getAiSettings(),
    enabled: !e2eMocks,
  });
  const modelsQuery = useQuery({
    queryKey: ["admin", "ai-models"],
    queryFn: () => adminApi.getAiModels(),
    enabled: !e2eMocks,
  });

  const settings = e2eMocks ? e2eMocks.mockPlatformAiSettings : settingsQuery.data;
  const models = e2eMocks ? e2eMocks.mockAiModels : (modelsQuery.data ?? []);
  const approvedModelCount = models.filter((model) => (model.enabled ?? true) && (model.provider_enabled ?? true)).length;
  const form = draft ?? settings ?? null;
  const isDirty = draft !== null && JSON.stringify(draft) !== JSON.stringify(settings ?? null);

  const saveMutation = useMutation({
    mutationFn: (data: PlatformAISettings) => adminApi.updateAiSettings(data),
    onSuccess: async (data) => {
      setDraft(data);
      setSaveNotice(t("admin.ai.saveNotice"));
      queryClient.setQueryData(["admin", "ai-settings"], data);
      await queryClient.invalidateQueries({ queryKey: ["admin", "ai-settings"] });
    },
  });

  const profileMap = form?.profiles ?? {};
  const profileOptions = buildProfileOptionsWithTranslator(profileMap, t);
  const roleOverrideOptions = buildOverrideOptionsWithTranslator(profileMap, t("admin.ai.inheritPlatformDefault"), t);
  const modelOptions = buildModelOptions(models, t);
  const shouldShowDetails = isExpanded || saveNotice != null || saveMutation.error instanceof ApiError;

  const updateRoleDefault = (role: keyof NonNullable<PlatformAISettings["role_defaults"]>, value: string) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base) {
        return current;
      }
      return {
        ...base,
        role_defaults: {
          ...(base.role_defaults ?? {}),
          [role]: value ? { profile: value } : null,
        },
      };
    });
  };

  const updateProfile = (
    profileName: string,
    field: keyof NonNullable<PlatformAISettings["profiles"]>[string],
    value: string | number | null,
  ) => {
    setDraft((current) => {
      const base = current ?? form;
      if (!base?.profiles?.[profileName]) {
        return current;
      }
      return {
        ...base,
        profiles: {
          ...base.profiles,
          [profileName]: {
            ...base.profiles[profileName],
            [field]: value,
          },
        },
      };
    });
  };

  const handleSave = () => {
    if (!form) {
      return;
    }
    setSaveNotice(null);
    saveMutation.mutate(form);
  };

  return (
    <section id="platform-ai-settings" className="space-y-6">
      <Surface padding="compact" className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("admin.ai.title")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("admin.ai.description")}
              </p>
            </div>
          )}
          trailing={(
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="neutral">{t("admin.ai.profilesCount", { count: formatDashboardNumber(language, Object.keys(profileMap).length) })}</Chip>
              <Chip tone="neutral">{t("admin.ai.modelsApprovedCount", { count: formatDashboardNumber(language, approvedModelCount) })}</Chip>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setIsExpanded((current) => !current)}
              >
                {shouldShowDetails ? t("admin.shared.hideDetails") : t("admin.ai.manage")}
              </Button>
            </div>
          )}
        />

        {!form ? (
          settingsQuery.isPending || modelsQuery.isPending ? (
            <div className="py-12 text-center text-sm text-[var(--text-secondary)]">{t("admin.ai.loading")}</div>
          ) : (
            <EmptyState
              title={t("admin.ai.loadFailedTitle")}
              description={settingsQuery.error instanceof ApiError ? settingsQuery.error.message : t("admin.ai.loadFailedDescription")}
              tone="danger"
            />
          )
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-3">
              <AdminStatCard
                label={t("admin.ai.stats.defaultProfile")}
                value={form.default_profile}
                tone="info"
              />
              <AdminStatCard
                label={t("admin.ai.stats.catalogProfiles")}
                value={formatDashboardNumber(language, Object.keys(profileMap).length)}
                tone="neutral"
              />
              <AdminStatCard
                label={t("admin.ai.stats.approvedModels")}
                value={formatDashboardNumber(language, approvedModelCount)}
                tone="neutral"
              />
            </div>

            {!shouldShowDetails ? (
              <Surface tone="muted" padding="compact" className="space-y-3">
                <p className="text-sm text-[var(--text-secondary)]">
                  {t("admin.ai.collapsedDescription")}
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <Chip tone="accent">{t("admin.ai.defaultProfileChip", { profile: form.default_profile })}</Chip>
                  {Object.entries(profileMap).slice(0, 3).map(([profileName, profile]) => (
                    <Chip key={profileName} tone="neutral">
                      {profileName}: {profile.model}
                    </Chip>
                  ))}
                </div>
              </Surface>
            ) : null}

            {shouldShowDetails ? (
              <>
            {saveNotice ? <Notice tone="success">{saveNotice}</Notice> : null}
            {saveMutation.error instanceof ApiError ? <Notice tone="danger">{saveMutation.error.message}</Notice> : null}

            <div className="grid gap-4 md:grid-cols-[1.2fr_0.8fr]">
              <Surface tone="muted" padding="compact" className="space-y-4">
                <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("admin.ai.inheritanceTitle")}</h3>
                <div className="grid gap-4 md:grid-cols-2">
                  <SelectField
                    label={t("admin.ai.platformDefaultProfile")}
                    options={profileOptions}
                    value={form.default_profile}
                    onChange={(event) =>
                      setDraft((current) => {
                        const base = current ?? form;
                        return base ? { ...base, default_profile: event.target.value } : current;
                      })
                    }
                    helperText={t("admin.ai.platformDefaultProfileHelper")}
                  />
                  <SelectField
                    label={t("admin.ai.keeperDefault")}
                    options={roleOverrideOptions}
                    value={form.role_defaults?.keeper?.profile ?? ""}
                    onChange={(event) => updateRoleDefault("keeper", event.target.value)}
                    helperText={t("admin.ai.keeperDefaultHelper")}
                  />
                  <SelectField
                    label={t("admin.ai.scoutDefault")}
                    options={roleOverrideOptions}
                    value={form.role_defaults?.scout?.profile ?? ""}
                    onChange={(event) => updateRoleDefault("scout", event.target.value)}
                    helperText={t("admin.ai.scoutDefaultHelper")}
                  />
                  <SelectField
                    label={t("admin.ai.queenDefault")}
                    options={roleOverrideOptions}
                    value={form.role_defaults?.queen?.profile ?? ""}
                    onChange={(event) => updateRoleDefault("queen", event.target.value)}
                    helperText={t("admin.ai.queenDefaultHelper")}
                  />
                </div>
              </Surface>

              <Surface tone="muted" padding="compact" className="space-y-4">
                <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("admin.ai.catalogStatusTitle")}</h3>
                <div className="space-y-3">
                  {Object.entries(profileMap).map(([profileName, profile]) => (
                    <div key={profileName} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <div className="text-sm font-semibold text-[var(--text-primary)]">{profileName}</div>
                          <div className="mt-1 text-xs text-[var(--text-tertiary)]">{summarizeProfileWithTranslator(profileName, profile, t)}</div>
                        </div>
                        <Chip tone={form.default_profile === profileName ? "accent" : "neutral"}>
                          {form.default_profile === profileName ? t("admin.ai.defaultBadge") : profile.model}
                        </Chip>
                      </div>
                    </div>
                  ))}
                </div>
              </Surface>
            </div>

            <Surface tone="muted" padding="compact" className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("admin.ai.profileBindingsTitle")}</h3>
                  <p className="text-sm text-[var(--text-secondary)]">
                    {t("admin.ai.profileBindingsDescription")}
                  </p>
                </div>
                <Button
                  variant={isDirty ? "primary" : "secondary"}
                  size="sm"
                  onClick={handleSave}
                  disabled={!form || !isDirty || saveMutation.isPending}
                >
                  {saveMutation.isPending ? t("admin.shared.saving") : t("admin.ai.save")}
                </Button>
              </div>
              <div className="grid gap-4 xl:grid-cols-3">
                {Object.entries(profileMap).map(([profileName, profile]) => (
                  <div key={profileName} className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] p-4">
                    <div className="mb-4 flex items-center justify-between gap-2">
                      <div className="text-sm font-semibold text-[var(--text-primary)]">{profileName}</div>
                      <Chip tone="neutral">{profile.provider ?? t("admin.shared.auto")}</Chip>
                    </div>
                    <div className="space-y-3">
                      <SelectField
                        label={t("admin.ai.backingModel")}
                        options={modelOptions}
                        value={profile.model}
                        onChange={(event) => updateProfile(profileName, "model", event.target.value)}
                      />
                      <div className="grid gap-3 sm:grid-cols-2">
                        <TextField
                          label={t("admin.ai.maxTokens")}
                          type="number"
                          min={1}
                          value={String(profile.max_tokens)}
                          onChange={(event) => updateProfile(profileName, "max_tokens", Number(event.target.value))}
                        />
                        <TextField
                          label={t("admin.ai.temperature")}
                          type="number"
                          min={0}
                          max={2}
                          step="0.1"
                          value={String(profile.temperature)}
                          onChange={(event) => updateProfile(profileName, "temperature", Number(event.target.value))}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </Surface>
              </>
            ) : null}
          </>
        )}
      </Surface>
    </section>
  );
}

function ProviderCatalogSection() {
  const { t, language } = useDashboardLanguage();
  const e2eMocks = useE2eMocks();
  const queryClient = useQueryClient();
  const [isExpanded, setIsExpanded] = useState(false);
  const [draftProviders, setDraftProviders] = useState<AIProviderEntry[] | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [secretDrafts, setSecretDrafts] = useState<Record<string, string>>({});
  const [secretNotices, setSecretNotices] = useState<Record<string, { tone: "success" | "danger"; message: string }>>({});
  const [activeSecretProviderId, setActiveSecretProviderId] = useState<string | null>(null);

  const providersQuery = useQuery({
    queryKey: ["admin", "ai-providers"],
    queryFn: () => adminApi.getAiProviders(),
    enabled: !e2eMocks,
  });
  const settingsQuery = useQuery({
    queryKey: ["admin", "ai-settings"],
    queryFn: () => adminApi.getAiSettings(),
    enabled: !e2eMocks,
  });

  const sourceProviders = e2eMocks ? e2eMocks.mockAiProviders : (providersQuery.data?.providers ?? []);
  const settings = e2eMocks ? e2eMocks.mockPlatformAiSettings : settingsQuery.data;
  const providerLoadError = providersQuery.error ?? settingsQuery.error;
  const providers = draftProviders ?? sourceProviders;
  const warningEntries = buildProviderUsageWarnings(providers, settings ?? null);
  const enabledProviderCount = providers.filter((provider) => provider.enabled ?? true).length;
  const totalModelCount = providers.reduce((count, provider) => count + (provider.models ?? []).length, 0);
  const enabledModelCount = providers.reduce(
    (count, provider) => count + (provider.models ?? []).filter((model) => model.enabled ?? true).length,
    0,
  );
  const readySecretCount = providers.filter((provider) => isSecretBindingReady(provider.secret_binding_status)).length;
  const isDirty = draftProviders !== null && !providerCatalogEquals(draftProviders, sourceProviders);
  const shouldShowDetails = isExpanded || isDirty || saveNotice != null;

  const saveMutation = useMutation({
    mutationFn: (data: AIProviderCatalogUpdateRequest) => adminApi.updateAiProviders(data),
    onSuccess: async (data) => {
      setDraftProviders(data.providers ?? []);
      setSaveNotice(t("admin.providers.saveNotice"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin", "ai-providers"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "ai-models"] }),
      ]);
    },
  });

  const updateProvider = (
    providerId: string,
    updater: (provider: AIProviderEntry) => AIProviderEntry,
  ) => {
    setDraftProviders((current) => {
      const base = current ?? sourceProviders;
      return base.map((provider) => (provider.provider_id === providerId ? updater(provider) : provider));
    });
    setSaveNotice(null);
  };

  const syncSecretResponse = (updatedProvider: AIProviderEntry) => {
    queryClient.setQueryData(
      ["admin", "ai-providers"],
      (current: { providers?: AIProviderEntry[] } | undefined) => ({
        providers: mergeProviderSecretState(current?.providers ?? sourceProviders, updatedProvider),
      }),
    );
    setDraftProviders((current) => current ? mergeProviderSecretState(current, updatedProvider) : current);
  };

  const setSecretMutation = useMutation({
    mutationFn: ({ providerId, secret }: { providerId: string; secret: string }) => adminApi.setAiProviderSecret(providerId, { secret }),
    onMutate: ({ providerId }) => {
      setActiveSecretProviderId(providerId);
      setSecretNotices((current) => {
        const next = { ...current };
        delete next[providerId];
        return next;
      });
    },
    onSuccess: (provider) => {
      syncSecretResponse(provider);
      setSecretDrafts((current) => ({ ...current, [provider.provider_id]: "" }));
      setSecretNotices((current) => ({
        ...current,
        [provider.provider_id]: {
          tone: "success",
          message: t("admin.providers.secret.saved"),
        },
      }));
    },
    onError: (error, variables) => {
      setSecretNotices((current) => ({
        ...current,
        [variables.providerId]: {
          tone: "danger",
          message: error instanceof ApiError ? error.message : t("admin.providers.secret.saveFailed"),
        },
      }));
    },
    onSettled: () => {
      setActiveSecretProviderId(null);
    },
  });

  const clearSecretMutation = useMutation({
    mutationFn: (providerId: string) => adminApi.clearAiProviderSecret(providerId),
    onMutate: (providerId) => {
      setActiveSecretProviderId(providerId);
      setSecretNotices((current) => {
        const next = { ...current };
        delete next[providerId];
        return next;
      });
    },
    onSuccess: (provider) => {
      syncSecretResponse(provider);
      setSecretDrafts((current) => ({ ...current, [provider.provider_id]: "" }));
      setSecretNotices((current) => ({
        ...current,
        [provider.provider_id]: {
          tone: "success",
          message: t("admin.providers.secret.cleared"),
        },
      }));
    },
    onError: (error, providerId) => {
      setSecretNotices((current) => ({
        ...current,
        [providerId]: {
          tone: "danger",
          message: error instanceof ApiError ? error.message : t("admin.providers.secret.clearFailed"),
        },
      }));
    },
    onSettled: () => {
      setActiveSecretProviderId(null);
    },
  });

  const handleSave = () => {
    setSaveNotice(null);
    saveMutation.mutate(buildProviderCatalogUpdateRequest(providers));
  };

  const focusProviderCard = (providerId: string) => {
    setIsExpanded(true);
    window.requestAnimationFrame(() => {
      const target = document.querySelector<HTMLElement>(`[data-testid="provider-card-${providerId}"]`);
      target?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  };

  return (
    <section id="provider-management" className="space-y-6">
      <Surface padding="compact" className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <h2 className="text-lg font-semibold text-[var(--text-primary)]">{t("admin.providers.title")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("admin.providers.description")}
              </p>
            </div>
          )}
          trailing={(
            <div className="flex flex-wrap items-center gap-2">
              <Chip tone="neutral">
                {t("admin.providers.providersOnlineCount", {
                  enabled: formatDashboardNumber(language, enabledProviderCount),
                  total: formatDashboardNumber(language, providers.length),
                })}
              </Chip>
              <Chip tone="neutral">
                {t("admin.providers.modelsApprovedCount", {
                  enabled: formatDashboardNumber(language, enabledModelCount),
                  total: formatDashboardNumber(language, totalModelCount),
                })}
              </Chip>
              <Button
                variant={isDirty ? "primary" : "secondary"}
                size="sm"
                onClick={handleSave}
                disabled={!shouldShowDetails || !isDirty || saveMutation.isPending}
              >
                {saveMutation.isPending ? t("admin.shared.saving") : t("admin.providers.save")}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setIsExpanded((current) => !current)}
              >
                {shouldShowDetails ? t("admin.shared.hideDetails") : t("admin.providers.manage")}
              </Button>
            </div>
          )}
        />

        {!settings || providersQuery.isPending || settingsQuery.isPending ? (
          providersQuery.isPending || settingsQuery.isPending ? (
            <div className="py-12 text-center text-sm text-[var(--text-secondary)]">{t("admin.providers.loading")}</div>
          ) : (
            <EmptyState
              title={t("admin.providers.loadFailedTitle")}
              description={providerLoadError instanceof ApiError ? providerLoadError.message : t("admin.providers.loadFailedDescription")}
              tone="danger"
            />
          )
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <AdminStatCard
                label={t("admin.providers.stats.providersEnabled")}
                value={`${formatDashboardNumber(language, enabledProviderCount)}/${formatDashboardNumber(language, providers.length)}`}
                tone="info"
              />
              <AdminStatCard
                label={t("admin.providers.stats.approvedModels")}
                value={`${formatDashboardNumber(language, enabledModelCount)}/${formatDashboardNumber(language, totalModelCount)}`}
                tone="neutral"
              />
              <AdminStatCard
                label={t("admin.providers.stats.readySecretBindings")}
                value={`${formatDashboardNumber(language, readySecretCount)}/${formatDashboardNumber(language, providers.length)}`}
                tone={readySecretCount === providers.length ? "success" : "warning"}
              />
              <AdminStatCard
                label={t("admin.providers.stats.activeProfiles")}
                value={formatDashboardNumber(language, Object.keys(settings.profiles ?? {}).length)}
                tone="neutral"
              />
            </div>

            {!shouldShowDetails ? (
              <>
                {warningEntries.length > 0 ? (
                  <Notice tone="warning">
                    <div className="space-y-3">
                      <p className="font-medium">{t("admin.providers.warningTitle")}</p>
                      <div className="space-y-1 text-sm">
                        {warningEntries.map((warning) => (
                          <p key={warning.providerId}>{formatProviderWarning(warning, t)}</p>
                        ))}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {warningEntries.map((warning) => (
                          <Button
                            key={warning.providerId}
                            type="button"
                            variant="secondary"
                            size="sm"
                            onClick={() => focusProviderCard(warning.providerId)}
                          >
                            {warning.providerDisplayName}
                          </Button>
                        ))}
                      </div>
                    </div>
                  </Notice>
                ) : null}
                <Surface tone="muted" padding="compact" className="space-y-3">
                  <p className="text-sm text-[var(--text-secondary)]">
                    {t("admin.providers.collapsedDescription")}
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    {providers.slice(0, 4).map((provider) => (
                      <Chip key={provider.provider_id} tone={provider.enabled ? "accent" : "neutral"}>
                        {t("admin.providers.providerChip", {
                          name: provider.display_name,
                          count: formatDashboardNumber(language, (provider.models ?? []).filter((model) => model.enabled ?? true).length),
                        })}
                      </Chip>
                    ))}
                  </div>
                </Surface>
              </>
            ) : (
              <>
                {saveNotice ? <Notice tone="success">{saveNotice}</Notice> : null}
                {saveMutation.error instanceof ApiError ? <Notice tone="danger">{saveMutation.error.message}</Notice> : null}
                {warningEntries.length > 0 ? (
                  <Notice tone="warning">
                    <div className="space-y-3">
                      <p className="font-medium">{t("admin.providers.warningTitle")}</p>
                      <div className="space-y-1 text-sm">
                        {warningEntries.map((warning) => (
                          <p key={warning.providerId}>
                            {formatProviderWarning(warning, t)}
                          </p>
                        ))}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {warningEntries.map((warning) => (
                          <Button
                            key={warning.providerId}
                            type="button"
                            variant="secondary"
                            size="sm"
                            onClick={() => focusProviderCard(warning.providerId)}
                          >
                            {warning.providerDisplayName}
                          </Button>
                        ))}
                      </div>
                    </div>
                  </Notice>
                ) : null}

                <div className="grid gap-4 xl:grid-cols-2">
                  {providers.map((provider) => {
                    const providerWarning = warningEntries.find((entry) => entry.providerId === provider.provider_id) ?? null;
                    const enabledModels = (provider.models ?? []).filter((model) => model.enabled ?? true).length;
                    const providerSecretNotice = secretNotices[provider.provider_id] ?? null;
                    const secretDraft = secretDrafts[provider.provider_id] ?? "";
                    const providerSupportsManagedSecret = canManageProviderSecret(provider);
                    const isSecretMutationPending = activeSecretProviderId === provider.provider_id
                      && (setSecretMutation.isPending || clearSecretMutation.isPending);

                    return (
                      <Surface
                        key={provider.provider_id}
                        tone="muted"
                        padding="compact"
                        className="space-y-4"
                        data-testid={`provider-card-${provider.provider_id}`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <h3 className="text-base font-semibold text-[var(--text-primary)]">{provider.display_name}</h3>
                              <Chip tone="neutral">{provider.provider_id}</Chip>
                              <StatusBadge
                                label={provider.enabled ? t("admin.shared.enabled") : t("admin.shared.disabled")}
                                tone={provider.enabled ? "success" : "warning"}
                              />
                            </div>
                            <p className="mt-1 text-sm text-[var(--text-secondary)]">
                              {t("admin.providers.providerSummary", {
                                adapter: provider.adapter_type,
                                enabled: formatDashboardNumber(language, enabledModels),
                                total: formatDashboardNumber(language, (provider.models ?? []).length),
                              })}
                            </p>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            <Chip tone="neutral">{describeEndpointMode(provider, t)}</Chip>
                            <StatusBadge
                              label={formatSecretBindingStatus(provider.secret_binding_status, t)}
                              tone={secretBindingTone(provider.secret_binding_status)}
                            />
                          </div>
                        </div>

                        {providerWarning ? (
                          <Notice tone="warning">{formatProviderWarning(providerWarning, t)}</Notice>
                        ) : null}
                        {providerSecretNotice ? (
                          <Notice tone={providerSecretNotice.tone}>{providerSecretNotice.message}</Notice>
                        ) : null}

                        <div className="grid gap-4 md:grid-cols-2">
                          <SelectField
                            label={t("admin.providers.fields.providerStatus", { name: provider.display_name })}
                            controlSize="sm"
                            value={provider.enabled ? "enabled" : "disabled"}
                            options={[
                              { value: "enabled", label: t("admin.shared.enabled") },
                              { value: "disabled", label: t("admin.shared.disabled") },
                            ]}
                            onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                              ...current,
                              enabled: event.target.value === "enabled",
                            }))}
                            helperText={t("admin.providers.fields.providerStatusHelper")}
                          />
                          <TextField
                            label={t("admin.providers.fields.displayName", { name: provider.display_name })}
                            controlSize="sm"
                            value={provider.display_name}
                            onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                              ...current,
                              display_name: event.target.value,
                            }))}
                            placeholder={t("admin.providers.fields.displayNamePlaceholder")}
                          />
                          <TextField
                            label={t("admin.providers.fields.baseUrlOverride", { name: provider.display_name })}
                            controlSize="sm"
                            value={provider.base_url_override ?? ""}
                            onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                              ...current,
                              base_url_override: event.target.value.trim() ? event.target.value : null,
                            }))}
                            placeholder={t("admin.providers.fields.baseUrlOverridePlaceholder")}
                            helperText={t("admin.providers.fields.baseUrlOverrideHelper")}
                            mono
                          />
                          <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
                            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                              {t("admin.providers.secret.title")}
                            </p>
                            <div className="mt-3 flex flex-wrap items-center gap-2">
                              <Chip tone="neutral">{t("admin.providers.secret.mode", { value: formatSecretBindingMode(provider.secret_binding_mode, t) })}</Chip>
                              <Chip tone="neutral">{t("admin.providers.secret.checked", { value: formatTimestamp(language, provider.secret_last_checked_at) })}</Chip>
                              <Chip tone="neutral">{t("admin.providers.secret.rotated", { value: formatTimestamp(language, provider.secret_last_rotated_at) })}</Chip>
                              <Chip tone="neutral">{t("admin.providers.secret.by", { value: provider.secret_last_rotated_by ?? "--" })}</Chip>
                              {provider.secret_masked_value ? <Chip tone="neutral">{t("admin.providers.secret.storedKey", { value: provider.secret_masked_value })}</Chip> : null}
                            </div>
                            <p className="mt-2 text-sm text-[var(--text-secondary)]">
                              {t("admin.providers.secret.description")}
                            </p>
                            {providerSupportsManagedSecret ? (
                              <div className="mt-4 space-y-3">
                                <TextField
                                  label={t("admin.providers.secret.apiKeyLabel", { name: provider.display_name })}
                                  controlSize="sm"
                                  type="password"
                                  value={secretDraft}
                                  onChange={(event) => setSecretDrafts((current) => ({
                                    ...current,
                                    [provider.provider_id]: event.target.value,
                                  }))}
                                  placeholder={t("admin.providers.secret.apiKeyPlaceholder")}
                                  helperText={t("admin.providers.secret.apiKeyHelper")}
                                  mono
                                />
                                <div className="flex flex-wrap gap-2">
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    onClick={() => setSecretMutation.mutate({
                                      providerId: provider.provider_id,
                                      secret: secretDraft,
                                    })}
                                    disabled={!secretDraft.trim() || isSecretMutationPending}
                                  >
                                    {isSecretMutationPending && setSecretMutation.isPending ? t("admin.shared.saving") : t("admin.providers.secret.save")}
                                  </Button>
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    onClick={() => clearSecretMutation.mutate(provider.provider_id)}
                                    disabled={!provider.secret_masked_value || isSecretMutationPending}
                                  >
                                    {isSecretMutationPending && clearSecretMutation.isPending ? t("admin.providers.secret.clearing") : t("admin.providers.secret.clear")}
                                  </Button>
                                </div>
                              </div>
                            ) : (
                              <p className="mt-4 text-sm text-[var(--text-secondary)]">
                                {t("admin.providers.secret.unmanagedDescription")}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="space-y-3">
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div>
                              <h4 className="text-sm font-semibold text-[var(--text-primary)]">{t("admin.providers.models.title")}</h4>
                              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                                {t("admin.providers.models.description")}
                              </p>
                            </div>
                            <Chip tone="neutral">
                              {t("admin.providers.models.enabledCount", {
                                enabled: formatDashboardNumber(language, enabledModels),
                                total: formatDashboardNumber(language, (provider.models ?? []).length),
                              })}
                            </Chip>
                          </div>

                          {(provider.models ?? []).length === 0 ? (
                            <EmptyState
                              title={t("admin.providers.models.emptyTitle")}
                              description={t("admin.providers.models.emptyDescription")}
                            />
                          ) : (
                            <div className="space-y-3">
                              {(provider.models ?? []).map((model) => {
                                const modelWarning = providerWarning?.disabledModels.find((entry) => entry.modelId === model.model_id) ?? null;
                                return (
                                  <div
                                    key={model.model_id}
                                    className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
                                  >
                                    <div className="flex flex-wrap items-start justify-between gap-3">
                                      <div>
                                        <div className="text-sm font-semibold text-[var(--text-primary)]">
                                          {model.display_name || model.model_id}
                                        </div>
                                        <div className="mt-1 break-all font-mono text-xs text-[var(--text-tertiary)]">
                                          {model.model_id}
                                        </div>
                                      </div>
                                      <div className="flex flex-wrap justify-end gap-2">
                                        <StatusBadge
                                          label={model.enabled ? t("admin.providers.models.approved") : t("admin.shared.disabled")}
                                          tone={model.enabled ? "success" : "warning"}
                                        />
                                        <StatusBadge
                                          label={formatPricingSource(model.pricing_source, t)}
                                          tone={pricingSourceTone(model.pricing_source)}
                                        />
                                      </div>
                                    </div>

                                    {modelWarning ? (
                                      <p className="mt-3 text-sm text-amber-900">
                                        {t("admin.providers.models.warning", {
                                          profiles: modelWarning.profiles.join(", "),
                                        })}
                                      </p>
                                    ) : null}

                                    <div className="mt-4 grid gap-3 md:grid-cols-[0.75fr_1.25fr]">
                                      <SelectField
                                        label={t("admin.providers.fields.modelStatus", { id: model.model_id })}
                                        controlSize="sm"
                                        value={model.enabled ? "enabled" : "disabled"}
                                        options={[
                                          { value: "enabled", label: t("admin.shared.enabled") },
                                          { value: "disabled", label: t("admin.shared.disabled") },
                                        ]}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, enabled: event.target.value === "enabled" }
                                              : currentModel
                                          )),
                                        }))}
                                      />
                                      <TextField
                                        label={t("admin.providers.fields.modelDisplayName", { id: model.model_id })}
                                        controlSize="sm"
                                        value={model.display_name ?? ""}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, display_name: event.target.value.trim() ? event.target.value : null }
                                              : currentModel
                                          )),
                                        }))}
                                        placeholder={t("admin.providers.fields.modelDisplayNamePlaceholder")}
                                      />
                                    </div>

                                    <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                                      <TextField
                                        label={t("admin.providers.fields.inputPrice", { id: model.model_id })}
                                        controlSize="sm"
                                        type="number"
                                        min="0"
                                        step="0.000001"
                                        value={formatPriceInput(model.input_price_usd_per_million)}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, input_price_usd_per_million: parseOptionalPriceInput(event.target.value) }
                                              : currentModel
                                          )),
                                        }))}
                                        placeholder={t("admin.providers.fields.pricePlaceholder")}
                                        helperText={t("admin.providers.fields.priceHelper")}
                                      />
                                      <TextField
                                        label={t("admin.providers.fields.outputPrice", { id: model.model_id })}
                                        controlSize="sm"
                                        type="number"
                                        min="0"
                                        step="0.000001"
                                        value={formatPriceInput(model.output_price_usd_per_million)}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, output_price_usd_per_million: parseOptionalPriceInput(event.target.value) }
                                              : currentModel
                                          )),
                                        }))}
                                        placeholder={t("admin.providers.fields.pricePlaceholder")}
                                        helperText={t("admin.providers.fields.priceHelper")}
                                      />
                                      <TextField
                                        label={t("admin.providers.fields.cacheReadPrice", { id: model.model_id })}
                                        controlSize="sm"
                                        type="number"
                                        min="0"
                                        step="0.000001"
                                        value={formatPriceInput(model.cache_read_price_usd_per_million)}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, cache_read_price_usd_per_million: parseOptionalPriceInput(event.target.value) }
                                              : currentModel
                                          )),
                                        }))}
                                        placeholder={t("admin.providers.fields.pricePlaceholder")}
                                      />
                                      <TextField
                                        label={t("admin.providers.fields.cacheWritePrice", { id: model.model_id })}
                                        controlSize="sm"
                                        type="number"
                                        min="0"
                                        step="0.000001"
                                        value={formatPriceInput(model.cache_write_price_usd_per_million)}
                                        onChange={(event) => updateProvider(provider.provider_id, (current) => ({
                                          ...current,
                                          models: (current.models ?? []).map((currentModel) => (
                                            currentModel.model_id === model.model_id
                                              ? { ...currentModel, cache_write_price_usd_per_million: parseOptionalPriceInput(event.target.value) }
                                              : currentModel
                                          )),
                                        }))}
                                        placeholder={t("admin.providers.fields.pricePlaceholder")}
                                      />
                                    </div>

                                    <div className="mt-4 flex flex-wrap items-center gap-2">
                                      <Chip tone="neutral">{t("admin.providers.models.context", { value: formatNumericValue(language, model.context_window) })}</Chip>
                                      <Chip tone="neutral">{t("admin.providers.models.maxOutput", { value: formatNumericValue(language, model.max_output) })}</Chip>
                                      <Chip tone="neutral">{provider.base_url_override ? t("admin.providers.models.usesProviderOverride") : t("admin.providers.models.endpoint", { value: model.base_url ?? t("admin.shared.default") })}</Chip>
                                      <Chip tone={model.pricing_source === "unconfigured" ? "warning" : "neutral"}>
                                        {t("admin.providers.models.pricing", {
                                          input: formatPriceLabel(model.input_price_usd_per_million),
                                          output: formatPriceLabel(model.output_price_usd_per_million),
                                        })}
                                      </Chip>
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      </Surface>
                    );
                  })}
                </div>
              </>
            )}
          </>
        )}
      </Surface>
    </section>
  );
}

function UsersSection() {
  const { t, language } = useDashboardLanguage();
  const { user: currentUser } = useAuth();
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [showCreateUserForm, setShowCreateUserForm] = useState(false);
  const [formData, setFormData] = useState<AddUserRequest & { activation_mode: ActivationMode }>({
    username: "",
    password: "",
    role: "pm",
    activation_mode: "pending_activation",
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [activationNotice, setActivationNotice] = useState<{
    user: AuthorizedUser;
    activation_url: string | null;
    context: "created" | "reissued";
  } | null>(null);
  const [copiedActivationUsername, setCopiedActivationUsername] = useState<string | null>(null);
  const [activationCopyError, setActivationCopyError] = useState(false);
  const [resetTarget, setResetTarget] = useState<AuthorizedUser | null>(null);
  const [bindingTarget, setBindingTarget] = useState<AuthorizedUser | null>(null);
  const [statusTarget, setStatusTarget] = useState<AuthorizedUser | null>(null);
  const [reactivationMode, setReactivationMode] = useState<ReactivationMode>("active");
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [usersPage, setUsersPage] = useState(1);

  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => adminApi.listUsers(),
    enabled: !e2eMocks,
  });
  const users = useMemo(
    () => (e2eMocks ? e2eMocks.mockAdminUsers : (usersQuery.data ?? [])),
    [e2eMocks, usersQuery.data],
  );
  const isPending = e2eMocks ? false : usersQuery.isPending;
  const error = e2eMocks ? null : usersQuery.error;
  const visibleActivationNotice = activationNotice;
  const totalUserPages = Math.max(1, Math.ceil(users.length / USERS_PAGE_SIZE));
  const currentUsersPage = Math.min(usersPage, totalUserPages);
  const pagedUsers = useMemo(
    () => paginateRows(users, currentUsersPage, USERS_PAGE_SIZE),
    [currentUsersPage, users],
  );
  const activationModeTabs: readonly TabOption<ActivationMode>[] = [
    { value: "pending_activation", label: t("admin.users.form.activationMode.requireActivation") },
    { value: "active", label: t("admin.users.form.activationMode.setPasswordNow") },
  ];

  const addUser = useMutation({
    mutationFn: (data: AddUserRequest) => adminApi.addUser(data),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setStatusNotice(null);
      setStatusError(null);
      setActivationNotice({
        user: result.user,
        activation_url: result.activation_url ?? null,
        context: "created",
      });
      setShowCreateUserForm(true);
      setFormData({
        username: "",
        password: "",
        role: "pm",
        activation_mode: "pending_activation",
      });
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(null);
    },
    onError: (result) => {
      setActivationNotice(null);
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(result instanceof ApiError ? result.message : t("admin.users.errors.addFailed"));
    },
  });

  const reissueActivation = useMutation({
    mutationFn: (username: string) => adminApi.reissueActivation(username),
    onSuccess: async (result: ReissueActivationResponse) => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setStatusNotice(null);
      setStatusError(null);
      setActivationNotice({
        user: result.user,
        activation_url: result.activation_url ?? null,
        context: "reissued",
      });
      setShowCreateUserForm(true);
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(null);
    },
    onError: (result) => {
      setFormError(result instanceof ApiError ? result.message : t("admin.users.errors.reissueFailed"));
    },
  });

  const updateUserStatus = useMutation({
    mutationFn: ({ username, status }: { username: string; status: UpdateUserStatusRequest["status"] }) => (
      adminApi.updateUserStatus(username, { status })
    ),
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setStatusTarget(null);
      setStatusError(null);
      if (result.activation_url) {
        setActivationNotice({
          user: result.user,
          activation_url: result.activation_url,
          context: "reissued",
        });
        setStatusNotice(null);
        return;
      }

      setActivationNotice(null);
      setStatusNotice(
        result.user.status === "disabled"
          ? t("admin.users.statusNotice.disabled", { username: result.user.username })
          : t("admin.users.statusNotice.active", { username: result.user.username }),
      );
    },
    onError: (result) => {
      setStatusNotice(null);
      setStatusError(result instanceof ApiError ? result.message : t("admin.users.errors.statusUpdateFailed"));
    },
  });

  const userColumns: DataTableColumn<AuthorizedUser>[] = [
    {
      key: "username",
      header: t("admin.users.table.username"),
      width: "w-[14%] min-w-[7rem]",
      renderCell: (user) => <DataCellText primary={user.username} primaryMono />,
    },
    {
      key: "role",
      header: t("admin.users.table.role"),
      width: "w-[10%] min-w-[6rem]",
      renderCell: (user) => <RoleBadge role={user.role} />,
    },
    {
      key: "status",
      header: t("admin.shared.status"),
      width: "w-[14%] min-w-[7rem]",
      renderCell: (user) => (
        <div className="space-y-1">
          <UserStatusBadge status={user.status ?? "active"} />
          {user.status_changed_at ? (
            <p className="text-[11px] leading-5 text-[var(--text-secondary)]">
              {t("admin.users.statusChanged", {
                value: formatTimestamp(language, user.status_changed_at),
                user: user.status_changed_by ?? "--",
              })}
            </p>
          ) : null}
        </div>
      ),
    },
    {
      key: "activation",
      header: t("admin.users.table.activation"),
      width: "w-[16%] min-w-[9rem]",
      renderCell: (user) => user.status === "pending_activation" && user.activation_expires_at
        ? <DataCellText primary={t("admin.users.activation.expires")} secondary={formatTimestamp(language, user.activation_expires_at)} secondaryMono />
        : <DataCellText primary="--" />,
    },
    {
      key: "identity",
      header: t("admin.users.table.identity"),
      width: "w-[18%] min-w-[9rem]",
      renderCell: (user) => (
        <div className="min-w-0">
          <p className="break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
            {user.feishu_user_id ?? "--"}
          </p>
          <p className="mt-1 break-all font-mono text-[11px] leading-5 text-[var(--text-secondary)]">
            {user.invited_by ?? "--"}
          </p>
        </div>
      ),
    },
    {
      key: "added",
      header: t("admin.users.table.added"),
      width: "w-[10%] min-w-[6.5rem]",
      renderCell: (user) => <DataCellText primary={formatDateOnly(language, user.created_at)} />,
    },
    {
      key: "actions",
      header: t("admin.shared.actions"),
      width: "w-[24%] min-w-[13rem]",
      renderCell: (user) => (
        <div className="flex max-w-[14rem] flex-wrap items-center justify-end gap-x-3 gap-y-1">
          <Button
            variant="plainPrimary"
            size="sm"
            onClick={() => setBindingTarget(user)}
            className="font-semibold"
          >
            {user.feishu_user_id ? t("admin.users.actions.editFeishuId") : t("admin.users.actions.bindFeishuId")}
          </Button>
          {user.status === "pending_activation" ? <IdentityBindingTooltip /> : null}
          <Button
            variant="plain"
            size="sm"
            onClick={() => setResetTarget(user)}
            disabled={user.status === "disabled"}
          >
            {t("admin.users.actions.resetPassword")}
          </Button>
          {user.status === "pending_activation" ? (
            <Button
              variant="plain"
              size="sm"
              disabled={reissueActivation.isPending}
              onClick={() => reissueActivation.mutate(user.username)}
            >
              {reissueActivation.isPending ? t("admin.users.actions.reissuing") : t("admin.users.actions.reissueActivation")}
            </Button>
          ) : null}
          {user.status === "disabled" ? (
            <Button
              variant="plain"
              size="sm"
              disabled={updateUserStatus.isPending}
              onClick={() => {
                setStatusNotice(null);
                setStatusError(null);
                setStatusTarget(user);
                setReactivationMode("active");
              }}
            >
              {t("admin.users.actions.reenable")}
            </Button>
          ) : (
            <Button
              variant="plainDanger"
              size="sm"
              disabled={updateUserStatus.isPending || currentUser?.username === user.username}
              onClick={() => {
                setStatusNotice(null);
                setStatusError(null);
                setStatusTarget(user);
              }}
            >
              {t("admin.users.actions.disable")}
            </Button>
          )}
        </div>
      ),
    },
  ];

  const copyActivationLink = async () => {
    if (!visibleActivationNotice?.activation_url) {
      return;
    }

    try {
      await navigator.clipboard.writeText(visibleActivationNotice.activation_url);
      setCopiedActivationUsername(visibleActivationNotice.user.username);
      setActivationCopyError(false);
    } catch {
      setCopiedActivationUsername(null);
      setActivationCopyError(true);
    }
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!formData.username.trim()) {
      return;
    }
    if (formData.activation_mode === "active" && !formData.password?.trim()) {
      return;
    }

    addUser.mutate({
      ...formData,
      username: formData.username.trim(),
      password: formData.password?.trim() || undefined,
      role: "pm",
    });
  };

  return (
    <section id="authorized-users" className="space-y-6">
      <Surface className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("admin.users.kicker")}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("admin.users.title")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("admin.users.description")}
              </p>
            </div>
          )}
          trailing={(
            <div className="flex flex-wrap items-center gap-2">
              {users.length > 0 ? <Chip tone="neutral">{t("admin.users.count", { count: formatDashboardNumber(language, users.length) })}</Chip> : null}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowCreateUserForm((current) => !current)}
              >
                {showCreateUserForm ? t("admin.shared.hideForm") : t("admin.users.add")}
              </Button>
            </div>
          )}
        />

        {showCreateUserForm ? (
          <Surface tone="tint" padding="compact" className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-[var(--text-primary)]">{t("admin.users.form.title")}</h3>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("admin.users.form.description")}
                </p>
              </div>
              <Chip tone="neutral">{t("admin.users.form.pmAccessOnly")}</Chip>
            </div>

            <Tabs
              value={formData.activation_mode}
              options={activationModeTabs}
              onChange={(value) => setFormData((current) => ({ ...current, activation_mode: value, password: value === "active" ? current.password : "" }))}
              ariaLabel={t("admin.users.form.activationModeAriaLabel")}
            />

            <form onSubmit={handleSubmit} className="grid gap-4 lg:grid-cols-[1fr_1fr_auto]">
              <TextField
                label={t("admin.users.form.username")}
                value={formData.username}
                onChange={(event) => setFormData((current) => ({ ...current, username: event.target.value }))}
                placeholder={t("admin.users.form.usernamePlaceholder")}
                autoComplete="off"
                required
              />
              {formData.activation_mode === "active" ? (
                <TextField
                  label={t("admin.users.form.temporaryPassword")}
                  type="password"
                  value={formData.password ?? ""}
                  onChange={(event) => setFormData((current) => ({ ...current, password: event.target.value }))}
                  placeholder={t("admin.users.form.temporaryPasswordPlaceholder")}
                  required
                />
              ) : (
                <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 text-sm text-[var(--text-secondary)]">
                  <p className="font-medium text-[var(--text-primary)]">{t("admin.users.form.recommendedFlowTitle")}</p>
                  <p className="mt-2">
                    {t("admin.users.form.recommendedFlowDescription")}
                  </p>
                </div>
              )}
              <div className="flex items-end">
              <Button type="submit" size="sm" disabled={addUser.isPending} className="w-full lg:w-auto">
                {addUser.isPending ? t("admin.users.adding") : t("admin.users.add")}
              </Button>
              </div>
            </form>
          </Surface>
        ) : null}

        {formError ? <Notice tone="danger">{formError}</Notice> : null}
        {statusNotice ? <Notice tone="success">{statusNotice}</Notice> : null}

        {visibleActivationNotice ? (
          <Surface tone="tint" className="space-y-4">
            <div>
              <p className="text-sm font-medium text-[var(--text-primary)]">
                {t("admin.users.notice.summary", {
                  username: visibleActivationNotice.user.username,
                  context: visibleActivationNotice.context === "created"
                    ? t("admin.users.notice.contextCreated")
                    : t("admin.users.notice.contextUpdated"),
                  status: visibleActivationNotice.user.status === "pending_activation"
                    ? t("admin.users.notice.statusPending")
                    : t("admin.users.notice.statusActive"),
                })}
              </p>
              {visibleActivationNotice.activation_url ? (
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("admin.users.notice.shareActivationLink")}
                </p>
              ) : (
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  {t("admin.users.notice.canSignInImmediately")}
                </p>
              )}
            </div>

            {visibleActivationNotice.activation_url ? (
              <>
                <div className="flex flex-wrap items-center gap-3">
                  <Button type="button" size="sm" variant="secondary" onClick={() => void copyActivationLink()}>
                    {copiedActivationUsername === visibleActivationNotice.user.username ? t("admin.shared.copied") : t("admin.users.notice.copyLink")}
                  </Button>
                  <span className="text-xs text-[var(--text-secondary)]">
                    {t("admin.users.notice.sendLinkHelper")}
                  </span>
                </div>
                <p className="break-all rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3 font-mono text-xs text-[var(--text-primary)]">
                  {visibleActivationNotice.activation_url}
                </p>
                {activationCopyError ? <Notice tone="danger">{t("admin.users.notice.copyFailed")}</Notice> : null}
              </>
            ) : null}
          </Surface>
        ) : null}

        <div className="space-y-4">
          <p className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-4 py-3 text-sm text-[var(--text-secondary)]">
            {t("admin.users.pendingHelp")}
          </p>

          {isPending ? (
            <div className="py-8 text-sm text-[var(--text-secondary)]">{t("admin.users.loading")}</div>
          ) : error ? (
            <EmptyState title={t("admin.users.loadFailedTitle")} description={t("admin.users.loadFailedDescription")} tone="danger" />
        ) : users.length === 0 ? (
          <EmptyState title={t("admin.users.emptyTitle")} description={t("admin.users.emptyDescription")} />
        ) : (
            <>
              <div className="md:hidden">
                <UsersMobileList
                  users={pagedUsers}
                  onBind={(user) => setBindingTarget(user)}
                  onReset={(user) => setResetTarget(user)}
                  onReissue={(username) => reissueActivation.mutate(username)}
                  onStatusChange={(user) => {
                    setStatusNotice(null);
                    setStatusError(null);
                    setStatusTarget(user);
                    setReactivationMode("active");
                  }}
                  reissuingUsername={reissueActivation.isPending ? reissueActivation.variables ?? null : null}
                  updatingStatusUsername={updateUserStatus.isPending ? updateUserStatus.variables?.username ?? null : null}
                />
              </div>
              <div className="hidden md:block">
                <DataTable
                  ariaLabel={t("admin.users.ariaLabel")}
                  columns={userColumns}
                  rows={pagedUsers}
                  getRowKey={(user) => user.username}
                  density="compact"
                />
              </div>
              <TablePagination
                page={currentUsersPage}
                pageSize={USERS_PAGE_SIZE}
                total={users.length}
                itemLabel={t("admin.users.paginationItemLabel")}
                onPageChange={setUsersPage}
              />
            </>
          )}
        </div>
      </Surface>

      {bindingTarget ? <IdentityBindingModal user={bindingTarget} onClose={() => setBindingTarget(null)} /> : null}
      {resetTarget ? <ResetPasswordModal user={resetTarget} onClose={() => setResetTarget(null)} /> : null}
      {statusTarget ? (
        <UserStatusChangeModal
          user={statusTarget}
          reactivationMode={reactivationMode}
          onReactivationModeChange={setReactivationMode}
          isPending={updateUserStatus.isPending}
          error={statusError}
          onClose={() => {
            setStatusError(null);
            setStatusTarget(null);
          }}
          onConfirm={() => updateUserStatus.mutate({
            username: statusTarget.username,
            status: statusTarget.status === "disabled" ? reactivationMode : "disabled",
          })}
        />
      ) : null}
    </section>
  );
}

function InviteCodesSection() {
  const { t, language } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [expiresHours, setExpiresHours] = useState("72");
  const [createError, setCreateError] = useState<string | null>(null);
  const [createdCode, setCreatedCode] = useState<InviteCodeInfo | null>(null);
  const [copiedCommandCode, setCopiedCommandCode] = useState<string | null>(null);
  const [copyErrorCode, setCopyErrorCode] = useState<string | null>(null);

  const codesQuery = useQuery({
    queryKey: ["admin", "invite-codes"],
    queryFn: () => adminApi.listInviteCodes(),
    enabled: !e2eMocks,
  });
  const codes = e2eMocks ? e2eMocks.mockInviteCodes : (codesQuery.data ?? []);
  const isPending = e2eMocks ? false : codesQuery.isPending;
  const error = e2eMocks ? null : codesQuery.error;

  const createCode = useMutation({
    mutationFn: () => adminApi.createInviteCode({ expires_in_hours: Number(expiresHours) }),
    onSuccess: (code) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "invite-codes"] });
      setCreatedCode(code);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(null);
    },
    onError: (result) => {
      setCreatedCode(null);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(result instanceof ApiError ? result.message : t("admin.invites.errors.createFailed"));
    },
  });

  const inviteColumns = useMemo<DataTableColumn<InviteCodeInfo>[]>(() => [
    {
      key: "code",
      header: t("admin.invites.table.code"),
      width: "w-[18%] min-w-[8rem]",
      renderCell: (code) => <DataCellText primary={code.code} primaryMono />,
    },
    {
      key: "status",
      header: t("admin.shared.status"),
      width: "w-[14%] min-w-[6.5rem]",
      renderCell: (code) => <InviteStatusBadge status={code.status} />,
    },
    {
      key: "expires",
      header: t("admin.invites.table.expires"),
      width: "w-[24%] min-w-[9.5rem]",
      renderCell: (code) => <DataCellText primary={formatTimestamp(language, code.expires_at)} />,
    },
    {
      key: "usedBy",
      header: t("admin.invites.table.usedBy"),
      width: "w-[18%] min-w-[7.5rem]",
      renderCell: (code) => (
        <p className="break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
          {code.used_by ?? "--"}
        </p>
      ),
    },
    {
      key: "actions",
      header: t("admin.shared.actions"),
      width: "w-[26%] min-w-[9.5rem]",
      renderCell: (code) => code.status === "active" ? (
        <div className="max-w-[11rem] space-y-2 text-right">
          <Button type="button" variant="secondary" size="sm" onClick={() => void copyInviteCommand(code.code, setCopiedCommandCode, setCopyErrorCode)}>
            {copiedCommandCode === code.code ? t("admin.shared.copied") : t("admin.invites.copyCommand")}
          </Button>
          <div className="text-[11px] text-[var(--text-secondary)]">{t("admin.invites.shareHelper")}</div>
          {copyErrorCode === code.code ? <div className="text-[11px] text-rose-700">{t("admin.invites.copyFailed")}</div> : null}
        </div>
      ) : (
        <DataCellText primary="--" />
      ),
    },
  ], [copiedCommandCode, copyErrorCode, language, t]);

  return (
    <section id="invite-codes">
      <Surface className="space-y-5">
        <TableToolbar
          leading={(
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("admin.invites.kicker")}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{t("admin.invites.title")}</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {t("admin.invites.description")}
              </p>
            </div>
          )}
          trailing={codes.length > 0 ? <Chip tone="neutral">{t("admin.invites.count", { count: formatDashboardNumber(language, codes.length) })}</Chip> : undefined}
        />

        <Surface tone="tint" className="grid gap-4 md:grid-cols-[18rem_auto] md:items-end">
          <SelectField
            label={t("admin.invites.expiry")}
            value={expiresHours}
            onChange={(event) => setExpiresHours(event.target.value)}
            options={[
              { value: "24", label: t("admin.invites.expiry24Hours") },
              { value: "72", label: t("admin.invites.expiry72Hours") },
              { value: "168", label: t("admin.invites.expiry7Days") },
            ]}
          />
          <div className="flex justify-start md:justify-end">
            <Button type="button" size="sm" onClick={() => createCode.mutate()} disabled={createCode.isPending}>
              {createCode.isPending ? t("admin.invites.generating") : t("admin.invites.generate")}
            </Button>
          </div>
        </Surface>

        {createError ? <Notice tone="danger">{createError}</Notice> : null}

        {createdCode ? (
          <Surface tone="tint" className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("admin.invites.created.sendExactMessage")}</p>
                <div className="mt-2 rounded-[1rem] bg-[var(--text-primary)] px-4 py-3 font-mono text-lg font-semibold text-white">
                  {`invite code ${createdCode.code}`}
                </div>
                <p className="mt-3 text-sm text-[var(--text-secondary)]">
                  {t("admin.invites.created.sendInstruction")}
                </p>
                <p className="mt-1 text-xs text-[var(--text-tertiary)]">
                  {t("admin.invites.created.afterVerify")}
                </p>
                <p className="mt-1 text-xs text-[var(--text-tertiary)]">
                  {t("admin.invites.created.notKeeper")}
                </p>
              </div>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => void copyInviteCommand(createdCode.code, setCopiedCommandCode, setCopyErrorCode)}
              >
                {copiedCommandCode === createdCode.code ? t("admin.shared.copied") : t("admin.invites.copyCommand")}
              </Button>
            </div>
            <div className="text-sm text-[var(--text-secondary)]">
              {copiedCommandCode === createdCode.code ? t("admin.invites.created.copiedNotice") : null}
              {copyErrorCode === createdCode.code ? t("admin.invites.copyFailed") : null}
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{t("admin.invites.created.rawCode")}</p>
              <p className="mt-2 font-mono text-lg font-semibold tracking-[0.18em] text-[var(--text-primary)]">{createdCode.code}</p>
              <p className="mt-2 text-sm text-[var(--text-secondary)]">{t("admin.invites.created.expiresAt", { value: formatTimestamp(language, createdCode.expires_at) })}</p>
            </div>
          </Surface>
        ) : null}

        {isPending ? (
          <div className="py-8 text-sm text-[var(--text-secondary)]">{t("admin.invites.loading")}</div>
        ) : error ? (
          <EmptyState title={t("admin.invites.loadFailedTitle")} description={t("admin.invites.loadFailedDescription")} tone="danger" />
        ) : codes.length === 0 ? (
          <EmptyState title={t("admin.invites.emptyTitle")} description={t("admin.invites.emptyDescription")} />
        ) : (
          <>
            <div className="md:hidden">
              <InviteCodesMobileList
                codes={codes}
                copiedCommandCode={copiedCommandCode}
                copyErrorCode={copyErrorCode}
                onCopy={(codeValue) => void copyInviteCommand(codeValue, setCopiedCommandCode, setCopyErrorCode)}
              />
            </div>
            <div className="hidden md:block">
              <DataTable ariaLabel={t("admin.invites.ariaLabel")} columns={inviteColumns} rows={codes} getRowKey={(code) => code.code} />
            </div>
          </>
        )}
      </Surface>
    </section>
  );
}

export function QueenRunsMobileList({
  runs,
  activeRunId,
  onSelectRun,
}: {
  runs: AgentRunListItem[];
  activeRunId: string | null;
  onSelectRun: (runId: string) => void;
}) {
  const { t, language } = useDashboardLanguage();
  return (
    <div className="space-y-3">
      {runs.map((run) => {
        const isActive = run.run_id === activeRunId;

        return (
          <article
            key={run.run_id}
            className={`overflow-hidden rounded-[1.1rem] border ${
              isActive
                ? "border-[var(--border-strong)] bg-[var(--surface-panel-tint)]"
                : "border-[var(--border-subtle)] bg-[var(--surface-panel)]"
            }`}
          >
            <button
              type="button"
              onClick={() => onSelectRun(run.run_id)}
              className="flex w-full cursor-pointer flex-col gap-4 px-4 py-4 text-left"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                    {t("admin.queen.runs.mobile.label")}
                  </p>
                  <p className="mt-1 text-sm font-medium text-[var(--text-primary)]">
                    {formatTimestamp(language, run.started_at)}
                  </p>
                </div>
                <StatusBadge label={formatRunStatusLabel(run.status, t)} tone={runStatusTone(run.status)} className="shrink-0" />
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                <MobileMetaCard label={t("admin.queen.runs.table.duration")} value={formatDuration(run.duration_ms, t)} />
                <MobileMetaCard
                  label={t("admin.queen.runs.table.usage")}
                  value={t("admin.queen.runs.usage.mobile", {
                    llm: formatDashboardNumber(language, run.llm_calls),
                    tool: formatDashboardNumber(language, run.tool_calls),
                  })}
                />
              </div>
              <div className="rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3">
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">
                  {t("admin.queen.runs.table.trace")}
                </p>
                <p className="mt-2 break-all font-mono text-xs leading-5 text-[var(--text-primary)]">
                  {run.trace_id ?? "--"}
                </p>
              </div>
              <div className="flex justify-end">
                <span className="inline-flex rounded-full border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-secondary)]">
                  {isActive ? t("admin.shared.selectedRun") : t("admin.shared.openDetails")}
                </span>
              </div>
            </button>
          </article>
        );
      })}
    </div>
  );
}

export function UsersMobileList({
  users,
  onBind,
  onReset,
  onReissue,
  onStatusChange,
  reissuingUsername,
  updatingStatusUsername,
}: {
  users: AuthorizedUser[];
  onBind: (user: AuthorizedUser) => void;
  onReset: (user: AuthorizedUser) => void;
  onReissue: (username: string) => void;
  onStatusChange: (user: AuthorizedUser) => void;
  reissuingUsername: string | null;
  updatingStatusUsername: string | null;
}) {
  const { t, language } = useDashboardLanguage();
  return (
    <div className="space-y-3">
      {users.map((user) => (
        <article
          key={user.username}
          className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("admin.users.mobile.label")}
              </p>
              <h3 className="mt-1 break-all font-mono text-sm font-semibold text-[var(--text-primary)]">
                {user.username}
              </h3>
            </div>
            <RoleBadge role={user.role} />
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <UserStatusBadge status={user.status ?? "active"} />
            <Chip tone="neutral">{t("admin.users.mobile.added", { value: formatDateOnly(language, user.created_at) })}</Chip>
          </div>
          {user.status_changed_at ? (
            <p className="mt-3 text-xs leading-5 text-[var(--text-secondary)]">
              {t("admin.users.statusChanged", {
                value: formatTimestamp(language, user.status_changed_at),
                user: user.status_changed_by ?? "--",
              })}
            </p>
          ) : null}
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <MobileMetaCard label={t("admin.users.mobile.feishu")} value={user.feishu_user_id ?? "--"} mono />
            <MobileMetaCard label={t("admin.users.mobile.invitedBy")} value={user.invited_by ?? "--"} mono />
            {user.status === "pending_activation" && user.activation_expires_at ? (
              <MobileMetaCard
                label={t("admin.users.mobile.activation")}
                value={t("admin.users.mobile.activationExpires", { value: formatTimestamp(language, user.activation_expires_at) })}
                className="sm:col-span-2"
              />
            ) : null}
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <Button variant="secondary" size="sm" className="w-full justify-center" onClick={() => onBind(user)}>
              {user.feishu_user_id ? t("admin.users.actions.editFeishuId") : t("admin.users.actions.bindFeishuId")}
            </Button>
            <Button variant="secondary" size="sm" className="w-full justify-center" onClick={() => onReset(user)} disabled={user.status === "disabled"}>
              {t("admin.users.actions.resetPassword")}
            </Button>
            {user.status === "pending_activation" ? (
              <Button
                variant="secondary"
                size="sm"
                className="w-full justify-center sm:col-span-2"
                onClick={() => onReissue(user.username)}
              >
                {reissuingUsername === user.username ? t("admin.users.actions.reissuing") : t("admin.users.actions.reissueActivation")}
              </Button>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              className="w-full justify-center sm:col-span-2"
              disabled={updatingStatusUsername === user.username}
              onClick={() => onStatusChange(user)}
            >
              {user.status === "disabled" ? t("admin.users.actions.reenable") : t("admin.users.actions.disable")}
            </Button>
          </div>
        </article>
      ))}
    </div>
  );
}

export function InviteCodesMobileList({
  codes,
  copiedCommandCode,
  copyErrorCode,
  onCopy,
}: {
  codes: InviteCodeInfo[];
  copiedCommandCode: string | null;
  copyErrorCode: string | null;
  onCopy: (code: string) => void;
}) {
  const { t, language } = useDashboardLanguage();
  return (
    <div className="space-y-3">
      {codes.map((code) => (
        <article
          key={code.code}
          className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("admin.invites.mobile.label")}
              </p>
              <p className="mt-1 break-all font-mono text-sm font-semibold text-[var(--text-primary)]">
                {code.code}
              </p>
            </div>
            <InviteStatusBadge status={code.status} />
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <MobileMetaCard label={t("admin.invites.table.expires")} value={formatTimestamp(language, code.expires_at)} />
            <MobileMetaCard label={t("admin.invites.table.usedBy")} value={code.used_by ?? "--"} mono />
          </div>
          {code.status === "active" ? (
            <div className="mt-4 space-y-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="w-full justify-center"
                onClick={() => onCopy(code.code)}
              >
                {copiedCommandCode === code.code ? t("admin.shared.copied") : t("admin.invites.copyCommand")}
              </Button>
              <p className="text-[11px] text-[var(--text-secondary)]">{t("admin.invites.shareHelper")}</p>
              {copyErrorCode === code.code ? (
                <p className="text-[11px] text-rose-700">{t("admin.invites.copyFailed")}</p>
              ) : null}
            </div>
          ) : null}
        </article>
      ))}
    </div>
  );
}

export function OrphanedProjectsMobileList({
  projects,
}: {
  projects: OrphanedProjectInfo[];
}) {
  const { t, language } = useDashboardLanguage();

  return (
    <div className="space-y-3">
      {projects.map((project) => (
        <article
          key={project.project_id}
          className="overflow-hidden rounded-[1.1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">
                {t("admin.maintenance.table.project")}
              </p>
              <h3 className="mt-1 text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]">
                {project.project_name}
              </h3>
              <p className="mt-1 break-all font-mono text-xs text-[var(--text-secondary)]">
                {project.project_id}
              </p>
            </div>
            <Chip tone="warning">{t("admin.maintenance.stats.actionNeeded")}</Chip>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <MobileMetaCard label={t("admin.maintenance.table.owner")} value={project.pm_user_id ?? "--"} />
            <MobileMetaCard label={t("admin.maintenance.table.created")} value={formatTimestamp(language, project.created_at)} />
            <MobileMetaCard
              label={t("admin.maintenance.table.config")}
              value={project.config_path}
              mono
              className="sm:col-span-2"
            />
          </div>
        </article>
      ))}
    </div>
  );
}

function MobileMetaCard({
  label,
  value,
  mono = false,
  className,
}: {
  label: string;
  value: string;
  mono?: boolean;
  className?: string;
}) {
  return (
    <div className={`rounded-[0.95rem] border border-[var(--border-subtle)] bg-[var(--surface-panel-muted)] px-3 py-3 ${className ?? ""}`}>
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-tertiary)]">{label}</p>
      <p
        className={`mt-2 text-sm leading-5 text-[var(--text-primary)] ${
          mono ? "break-all font-mono text-xs" : "[overflow-wrap:anywhere]"
        }`}
      >
        {value}
      </p>
    </div>
  );
}

function RoleBadge({ role }: { role: "pm" | "admin" }) {
  const { t } = useDashboardLanguage();
  return <Chip tone={role === "admin" ? "accent" : "neutral"}>{role === "admin" ? t("admin.shared.adminRole") : t("admin.shared.pmRole")}</Chip>;
}

function QueenStatusBadge({ status }: { status: QueenMonitorStatus["current_status"] }) {
  const { t } = useDashboardLanguage();
  return <StatusBadge label={formatQueenStatusLabel(status, t)} tone={queenStatusTone(status)} />;
}

function UserStatusBadge({ status }: { status: "pending_activation" | "active" | "disabled" }) {
  const { t } = useDashboardLanguage();
  return <StatusBadge label={formatUserStatusLabel(status, t)} tone={USER_STATUS_TONES[status]} />;
}

function InviteStatusBadge({ status }: { status: "active" | "used" | "expired" }) {
  const { t } = useDashboardLanguage();
  return <StatusBadge label={formatInviteStatusLabel(status, t)} tone={INVITE_STATUS_TONES[status]} />;
}

function IdentityBindingTooltip() {
  const { t } = useDashboardLanguage();
  return (
    <Tooltip content={t("admin.users.binding.tooltip")}>
      <IconButton aria-label={t("admin.users.binding.tooltipAriaLabel")} icon={<span className="text-[13px] font-semibold">i</span>} />
    </Tooltip>
  );
}

function IdentityBindingModal({
  user,
  onClose,
}: {
  user: AuthorizedUser;
  onClose: () => void;
}) {
  const { t } = useDashboardLanguage();
  const queryClient = useQueryClient();
  const [feishuUserId, setFeishuUserId] = useState(user.feishu_user_id ?? "");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const updateBinding = useMutation({
    mutationFn: async () => {
      return adminApi.updateFeishuBinding(user.username, {
        feishu_user_id: feishuUserId.trim() || null,
      });
    },
    onSuccess: async () => {
      setSuccess(true);
      setError("");
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: (result) => {
      setError(result instanceof ApiError ? result.message : t("admin.users.binding.errors.updateFailed"));
    },
  });

  return (
    <Modal
      open
      title={t("admin.users.binding.title")}
      description={t("admin.users.binding.description", { username: user.username })}
      onClose={onClose}
      footer={(
        <>
          <Button type="button" variant="secondary" onClick={onClose}>{t("admin.shared.cancel")}</Button>
          <Button type="button" onClick={() => updateBinding.mutate()} disabled={updateBinding.isPending}>
            {updateBinding.isPending ? t("admin.shared.saving") : t("admin.users.binding.save")}
          </Button>
        </>
      )}
    >
      <div className="space-y-4">
        <Notice tone="warning">{t("admin.users.binding.warning")}</Notice>
        {success ? <Notice tone="success">{t("admin.users.binding.saved")}</Notice> : null}
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <TextField
          label={t("admin.users.binding.fieldLabel")}
          value={feishuUserId}
          onChange={(event) => setFeishuUserId(event.target.value)}
          placeholder={t("admin.users.binding.fieldPlaceholder")}
          autoFocus
          mono
        />
        <p className="text-xs text-[var(--text-secondary)]">
          {t("admin.users.binding.fieldHelper")}
        </p>
      </div>
    </Modal>
  );
}

function ResetPasswordModal({
  user,
  onClose,
}: {
  user: AuthorizedUser;
  onClose: () => void;
}) {
  const { t } = useDashboardLanguage();
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const reset = useMutation({
    mutationFn: async () => {
      return adminApi.resetPassword(user.username, { new_password: newPassword });
    },
    onSuccess: () => setSuccess(true),
    onError: (result) => {
      setError(result instanceof ApiError ? result.message : t("admin.users.password.errors.resetFailed"));
    },
  });

  const handleSubmit = () => {
    setError("");
    if (newPassword.length < 8) {
      setError(t("admin.users.password.errors.minLength"));
      return;
    }
    if (newPassword !== confirm) {
      setError(t("admin.users.password.errors.mismatch"));
      return;
    }
    reset.mutate();
  };

  return (
    <Modal
      open
      title={t("admin.users.password.title")}
      description={t("admin.users.password.description", { username: user.username })}
      onClose={onClose}
      footer={success ? <Button type="button" variant="secondary" onClick={onClose}>{t("admin.shared.close")}</Button> : (
        <>
          <Button type="button" variant="secondary" onClick={onClose}>{t("admin.shared.cancel")}</Button>
          <Button type="button" onClick={handleSubmit} disabled={reset.isPending}>
            {reset.isPending ? t("admin.users.password.resetting") : t("admin.users.actions.resetPassword")}
          </Button>
        </>
      )}
    >
      <div className="space-y-4">
        {success ? (
          <Notice tone="success">{t("admin.users.password.saved")}</Notice>
        ) : (
          <>
            {error ? <Notice tone="danger">{error}</Notice> : null}
            <Surface tone="tint" padding="compact">
              <p className="text-sm text-[var(--text-secondary)]">{t("admin.users.password.deliveryNote")}</p>
            </Surface>
            <TextField
              label={t("admin.users.password.newPassword")}
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              placeholder={t("admin.users.password.newPasswordPlaceholder")}
              autoFocus
            />
            <TextField
              label={t("admin.users.password.confirmPassword")}
              type="password"
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              placeholder={t("admin.users.password.confirmPasswordPlaceholder")}
            />
          </>
        )}
      </div>
    </Modal>
  );
}

function UserStatusChangeModal({
  user,
  reactivationMode,
  onReactivationModeChange,
  isPending,
  error,
  onClose,
  onConfirm,
}: {
  user: AuthorizedUser;
  reactivationMode: ReactivationMode;
  onReactivationModeChange: (value: ReactivationMode) => void;
  isPending: boolean;
  error: string | null;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const { t } = useDashboardLanguage();
  const reactivationTabs: readonly TabOption<ReactivationMode>[] = [
    { value: "active", label: t("admin.users.statusChange.mode.active") },
    { value: "pending_activation", label: t("admin.users.statusChange.mode.pending") },
  ];
  const isDisabled = user.status === "disabled";

  return (
    <Modal
      open
      title={isDisabled ? t("admin.users.statusChange.reenableTitle") : t("admin.users.statusChange.disableTitle")}
      description={isDisabled
        ? t("admin.users.statusChange.reenableDescription", { username: user.username })
        : t("admin.users.statusChange.disableDescription", { username: user.username })}
      onClose={onClose}
      footer={(
        <>
          <Button type="button" variant="secondary" onClick={onClose} disabled={isPending}>
            {t("admin.shared.cancel")}
          </Button>
          <Button type="button" onClick={onConfirm} disabled={isPending}>
            {isPending
              ? t("admin.shared.saving")
              : (isDisabled ? t("admin.users.actions.reenable") : t("admin.users.actions.disable"))}
          </Button>
        </>
      )}
    >
      <div className="space-y-4">
        {error ? <Notice tone="danger">{error}</Notice> : null}
        {isDisabled ? (
          <>
            <Tabs
              value={reactivationMode}
              options={reactivationTabs}
              onChange={onReactivationModeChange}
              ariaLabel={t("admin.users.statusChange.mode.ariaLabel")}
            />
            <Surface tone="tint" padding="compact">
              <p className="text-sm text-[var(--text-secondary)]">
                {reactivationMode === "pending_activation"
                  ? t("admin.users.statusChange.pendingHelp")
                  : t("admin.users.statusChange.activeHelp")}
              </p>
            </Surface>
          </>
        ) : (
          <Surface tone="tint" padding="compact" className="space-y-3">
            <p className="text-sm text-[var(--text-secondary)]">
              {t("admin.users.statusChange.disableHelp")}
            </p>
            <ul className="list-disc space-y-2 pl-5 text-sm text-[var(--text-secondary)]">
              <li>{t("admin.users.statusChange.disableSessionImpact")}</li>
              <li>{t("admin.users.statusChange.disableProjectOwnerWarning")}</li>
            </ul>
          </Surface>
        )}
      </div>
    </Modal>
  );
}

function AdminStatCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "success" | "warning" | "danger" | "info" | "neutral";
}) {
  return (
    <div className="rounded-[1rem] border border-[var(--border-subtle)] bg-[var(--surface-panel)] px-4 py-3">
      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--text-tertiary)]">{label}</div>
      <div className="mt-2 flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${STAT_DOT_TONES[tone]}`} />
        <span className="text-sm font-semibold text-[var(--text-primary)]">{value}</span>
      </div>
    </div>
  );
}

function buildModelOptions(
  models: AIModelCatalogEntry[],
  t: ReturnType<typeof useDashboardLanguage>["t"],
) {
  return models.map((model) => {
    const label = model.display_name ? `${model.display_name} - ${model.provider}` : `${model.model_id} - ${model.provider}`;
    const availability = (model.enabled ?? true) && (model.provider_enabled ?? true)
      ? ""
      : t("admin.providers.models.disabledSuffix");
    return {
      value: model.model_id,
      label: `${label}${availability}`,
    };
  });
}

export function ArchiveMaintenanceNotice({
  notice,
}: {
  notice: ArchiveMaintenanceNoticeState;
}) {
  const { t } = useDashboardLanguage();
  const auditHref = buildArchiveAuditHref(notice);
  const hasSkips = notice.skippedProjects.length > 0;

  return (
    <Notice tone={hasSkips ? "warning" : "success"}>
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-medium">
            {hasSkips
              ? t("admin.maintenance.notice.summaryPartial", {
                archivedCount: notice.archivedProjects.length,
                skippedCount: notice.skippedProjects.length,
              })
              : t("admin.maintenance.notice.summarySuccess", {
                archivedCount: notice.archivedProjects.length,
              })}
          </p>
          {auditHref ? <ActionLink href={auditHref}>{t("admin.maintenance.notice.openAudit")}</ActionLink> : null}
        </div>

        {notice.archivedProjects.length > 0 ? (
          <div className="space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-current/75">
              {t("admin.maintenance.notice.archivedListTitle")}
            </p>
            <ul className="space-y-2">
              {notice.archivedProjects.map((project) => (
                <li
                  key={project.project_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-[0.9rem] border border-current/15 bg-white/70 px-3 py-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-current">{project.project_name}</p>
                    <p className="break-all font-mono text-xs text-current/80">{project.project_id}</p>
                  </div>
                  <ActionLink href={`/projects/${project.project_id}`}>
                    {t("admin.maintenance.notice.inspectArchived")}
                  </ActionLink>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {notice.skippedProjects.length > 0 ? (
          <div className="space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-current/75">
              {t("admin.maintenance.notice.skippedListTitle")}
            </p>
            <ul className="space-y-2">
              {notice.skippedProjects.map((project) => (
                <li
                  key={project.project_id}
                  className="rounded-[0.9rem] border border-current/15 bg-white/60 px-3 py-2"
                >
                  <p className="font-medium text-current">{project.project_name ?? project.project_id}</p>
                  {project.project_name ? (
                    <p className="break-all font-mono text-xs text-current/80">{project.project_id}</p>
                  ) : null}
                  <p className="mt-1 text-xs text-current/80">{project.message}</p>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </Notice>
  );
}

function Notice({
  children,
  tone,
}: {
  children: ReactNode;
  tone: "success" | "warning" | "danger";
}) {
  const classes = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    warning: "border-amber-200 bg-amber-50 text-amber-900",
    danger: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return <div className={`rounded-[1rem] border px-4 py-3 text-sm ${classes[tone]}`}>{children}</div>;
}

type ProviderModelUsageWarning = {
  modelId: string;
  modelDisplayName: string;
  profiles: string[];
};

type ProviderUsageWarning = {
  providerId: string;
  providerDisplayName: string;
  disabledProviderProfiles: string[];
  disabledModels: ProviderModelUsageWarning[];
};

export function buildProviderCatalogUpdateRequest(providers: AIProviderEntry[]): AIProviderCatalogUpdateRequest {
  return {
    providers: providers.map((provider) => ({
      provider_id: provider.provider_id,
      enabled: provider.enabled ?? true,
      display_name: provider.display_name,
      base_url_override: provider.base_url_override ?? null,
      models: (provider.models ?? []).map((model) => ({
        model_id: model.model_id,
        enabled: model.enabled ?? true,
        display_name: model.display_name ?? null,
        input_price_usd_per_million: model.input_price_usd_per_million ?? null,
        output_price_usd_per_million: model.output_price_usd_per_million ?? null,
        cache_read_price_usd_per_million: model.cache_read_price_usd_per_million ?? null,
        cache_write_price_usd_per_million: model.cache_write_price_usd_per_million ?? null,
      })),
    })),
  };
}

export function buildProviderUsageWarnings(
  providers: AIProviderEntry[],
  settings: PlatformAISettings | null,
): ProviderUsageWarning[] {
  if (!settings) {
    return [];
  }

  const providerByModelId = new Map<string, string>();
  for (const provider of providers) {
    for (const model of provider.models ?? []) {
      providerByModelId.set(model.model_id, provider.provider_id);
    }
  }

  return providers
    .map((provider) => {
      const disabledProviderProfiles: string[] = [];
      const disabledModels = new Map<string, ProviderModelUsageWarning>();
      const profileEntries = Object.entries(settings.profiles ?? {});

      for (const [profileName, profile] of profileEntries) {
        const boundProviderId = profile.provider ?? providerByModelId.get(profile.model);
        if (boundProviderId !== provider.provider_id) {
          continue;
        }

        if (!(provider.enabled ?? true)) {
          disabledProviderProfiles.push(profileName);
        }

        const boundModel = (provider.models ?? []).find((model) => model.model_id === profile.model);
        if (boundModel && !(boundModel.enabled ?? true)) {
          const entry = disabledModels.get(boundModel.model_id) ?? {
            modelId: boundModel.model_id,
            modelDisplayName: boundModel.display_name ?? boundModel.model_id,
            profiles: [],
          };
          entry.profiles.push(profileName);
          disabledModels.set(boundModel.model_id, entry);
        }
      }

      return {
        providerId: provider.provider_id,
        providerDisplayName: provider.display_name,
        disabledProviderProfiles,
        disabledModels: Array.from(disabledModels.values()).sort((left, right) => left.modelId.localeCompare(right.modelId)),
      } satisfies ProviderUsageWarning;
    })
    .filter((warning) => warning.disabledProviderProfiles.length > 0 || warning.disabledModels.length > 0);
}

function providerCatalogEquals(left: AIProviderEntry[], right: AIProviderEntry[]): boolean {
  return JSON.stringify(buildProviderCatalogUpdateRequest(left)) === JSON.stringify(buildProviderCatalogUpdateRequest(right));
}

function mergeProviderSecretState(
  providers: AIProviderEntry[],
  updatedProvider: AIProviderEntry,
): AIProviderEntry[] {
  return providers.map((provider) => (
    provider.provider_id === updatedProvider.provider_id
      ? {
        ...provider,
        secret_binding_mode: updatedProvider.secret_binding_mode,
        secret_binding_status: updatedProvider.secret_binding_status,
        secret_masked_value: updatedProvider.secret_masked_value ?? null,
        secret_last_checked_at: updatedProvider.secret_last_checked_at ?? null,
        secret_last_rotated_at: updatedProvider.secret_last_rotated_at ?? null,
        secret_last_rotated_by: updatedProvider.secret_last_rotated_by ?? null,
      }
      : provider
  ));
}

function formatProviderWarning(warning: ProviderUsageWarning, t: ReturnType<typeof useDashboardLanguage>["t"]): string {
  const messages: string[] = [];
  if (warning.disabledProviderProfiles.length > 0) {
    messages.push(
      t("admin.providers.warning.providerProfiles", {
        provider: warning.providerDisplayName,
        profiles: warning.disabledProviderProfiles.join(", "),
      }),
    );
  }
  for (const modelWarning of warning.disabledModels) {
    messages.push(
      t("admin.providers.warning.modelProfiles", {
        model: modelWarning.modelDisplayName,
        profiles: modelWarning.profiles.join(", "),
      }),
    );
  }
  return messages.join(". ");
}

function describeEndpointMode(provider: AIProviderEntry, t: ReturnType<typeof useDashboardLanguage>["t"]): string {
  return provider.base_url_override ? t("admin.providers.endpoint.customOverride") : t("admin.providers.endpoint.modelDefaults");
}

function canManageProviderSecret(provider: AIProviderEntry): boolean {
  return provider.provider_id !== "ollama";
}

function formatNumericValue(language: ReturnType<typeof useDashboardLanguage>["language"], value: number | null | undefined): string {
  if (value == null) {
    return "--";
  }
  return formatDashboardNumber(language, value);
}

function formatPriceInput(value: number | null | undefined): string {
  return value == null ? "" : String(value);
}

function parseOptionalPriceInput(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) {
    return null;
  }
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
}

function formatPriceLabel(value: number | null | undefined): string {
  return value == null ? "--" : `$${value}/M`;
}

function formatPricingSource(
  source: string | null | undefined,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (source === "default") {
    return t("admin.providers.pricing.default");
  }
  if (source === "admin") {
    return t("admin.providers.pricing.configured");
  }
  return t("admin.providers.pricing.required");
}

function pricingSourceTone(
  source: string | null | undefined,
): "success" | "warning" | "danger" | "neutral" {
  if (source === "admin") {
    return "success";
  }
  if (source === "unconfigured") {
    return "warning";
  }
  return "neutral";
}

function isSecretBindingReady(status: string): boolean {
  return status === "bound" || status === "configured" || status === "ready" || status === "healthy";
}

function secretBindingTone(status: string): "success" | "warning" | "danger" | "neutral" {
  if (status === "bound" || status === "configured" || status === "ready" || status === "healthy") {
    return "success";
  }
  if (status === "missing" || status === "failed" || status === "error") {
    return "danger";
  }
  if (status === "unknown" || status === "unchecked" || status === "pending") {
    return "warning";
  }
  return "neutral";
}

const USER_STATUS_TONES = {
  pending_activation: "warning",
  active: "success",
  disabled: "neutral",
} as const;

const INVITE_STATUS_TONES = {
  active: "success",
  used: "neutral",
  expired: "danger",
} as const;

const STAT_DOT_TONES = {
  success: "bg-emerald-500",
  warning: "bg-amber-500",
  danger: "bg-rose-500",
  info: "bg-sky-500",
  neutral: "bg-slate-400",
} as const;

function queenStatusTone(status: QueenMonitorStatus["current_status"]) {
  const tones: Record<QueenMonitorStatus["current_status"], "success" | "info" | "warning" | "danger" | "neutral"> = {
    healthy: "success",
    running: "info",
    delayed: "warning",
    failed: "danger",
    never_run: "neutral",
  };
  return tones[status];
}

function runStatusTone(status: AgentRunListItem["status"]) {
  const tones: Record<AgentRunListItem["status"], "success" | "warning" | "danger"> = {
    completed: "success",
    running: "warning",
    failed: "danger",
  };
  return tones[status];
}

function formatTimestamp(language: ReturnType<typeof useDashboardLanguage>["language"], value: string | null | undefined): string {
  if (!value) {
    return "--";
  }
  return formatDashboardDateTime(language, value);
}

function formatDateOnly(language: ReturnType<typeof useDashboardLanguage>["language"], value: string): string {
  return formatDashboardDate(language, value);
}

function formatDuration(durationMs: number | null | undefined, t: ReturnType<typeof useDashboardLanguage>["t"]): string {
  if (durationMs == null) {
    return "--";
  }
  if (durationMs < 1000) {
    return t("admin.shared.durationMs", { value: durationMs });
  }
  return t("admin.shared.durationSeconds", { value: (durationMs / 1000).toFixed(1) });
}

function formatRelativeMinutes(language: ReturnType<typeof useDashboardLanguage>["language"], targetAt: string | null | undefined): string {
  if (!targetAt) {
    return "--";
  }
  return formatDashboardRelativeTargetTime(language, targetAt);
}

function describeQueenSla(
  status: QueenMonitorStatus,
  language: ReturnType<typeof useDashboardLanguage>["language"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  if (status.current_status === "healthy") {
    return t("admin.queen.sla.healthy", { relative: formatRelativeMinutes(language, status.next_scheduled_run_at) });
  }
  if (status.current_status === "running") {
    return t("admin.queen.sla.running", { relative: formatRelativeMinutes(language, status.last_heartbeat_at) });
  }
  if (status.current_status === "delayed") {
    return t("admin.queen.sla.delayed", { relative: formatRelativeMinutes(language, status.next_scheduled_run_at) });
  }
  if (status.current_status === "failed") {
    return t("admin.queen.sla.failed", { relative: formatRelativeMinutes(language, status.last_finished_at ?? status.last_heartbeat_at) });
  }
  return t("admin.queen.sla.neverRun");
}

function formatRunStatusLabel(
  status: AgentRunListItem["status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  const labels: Record<AgentRunListItem["status"], string> = {
    completed: t("admin.shared.runStatus.completed"),
    running: t("admin.shared.runStatus.running"),
    failed: t("admin.shared.runStatus.failed"),
  };
  return labels[status];
}

function formatQueenStatusLabel(
  status: QueenMonitorStatus["current_status"],
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  const labels: Record<QueenMonitorStatus["current_status"], string> = {
    healthy: t("admin.shared.queenStatus.healthy"),
    running: t("admin.shared.queenStatus.running"),
    delayed: t("admin.shared.queenStatus.delayed"),
    failed: t("admin.shared.queenStatus.failed"),
    never_run: t("admin.shared.queenStatus.neverRun"),
  };
  return labels[status];
}

function formatUserStatusLabel(
  status: "pending_activation" | "active" | "disabled",
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  const labels = {
    pending_activation: t("admin.shared.userStatus.pendingActivation"),
    active: t("admin.shared.userStatus.active"),
    disabled: t("admin.shared.userStatus.disabled"),
  } as const;
  return labels[status];
}

function formatInviteStatusLabel(
  status: "active" | "used" | "expired",
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  const labels = {
    active: t("admin.shared.inviteStatus.active"),
    used: t("admin.shared.inviteStatus.used"),
    expired: t("admin.shared.inviteStatus.expired"),
  } as const;
  return labels[status];
}

function formatSecretBindingMode(
  mode: string,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  const labels: Record<string, string> = {
    env: t("admin.shared.secretBindingMode.env"),
    runtime: t("admin.shared.secretBindingMode.runtime"),
    gateway_managed: t("admin.shared.secretBindingMode.gatewayManaged"),
    managed: t("admin.shared.secretBindingMode.managed"),
  };
  return labels[mode] ?? humanizeEnumLabel(mode);
}

function formatSecretBindingStatus(
  status: string,
  t: ReturnType<typeof useDashboardLanguage>["t"],
): string {
  const labels: Record<string, string> = {
    bound: t("admin.shared.secretBindingStatus.bound"),
    configured: t("admin.shared.secretBindingStatus.configured"),
    ready: t("admin.shared.secretBindingStatus.ready"),
    healthy: t("admin.shared.secretBindingStatus.healthy"),
    missing: t("admin.shared.secretBindingStatus.missing"),
    failed: t("admin.shared.secretBindingStatus.failed"),
    error: t("admin.shared.secretBindingStatus.error"),
    unknown: t("admin.shared.secretBindingStatus.unknown"),
    unchecked: t("admin.shared.secretBindingStatus.unchecked"),
    pending: t("admin.shared.secretBindingStatus.pending"),
  };
  return labels[status] ?? humanizeEnumLabel(status);
}

function humanizeEnumLabel(value: string): string {
  return value.replace(/_/g, " ");
}

function paginateRows<T>(rows: T[], page: number, pageSize: number) {
  const start = (page - 1) * pageSize;
  return rows.slice(start, start + pageSize);
}

async function copyInviteCommand(
  code: string,
  setCopiedCommandCode: (code: string | null) => void,
  setCopyErrorCode: (code: string | null) => void,
) {
  try {
    await navigator.clipboard.writeText(`invite code ${code}`);
    setCopiedCommandCode(code);
    setCopyErrorCode(null);
  } catch {
    setCopiedCommandCode(null);
    setCopyErrorCode(code);
  }
}
