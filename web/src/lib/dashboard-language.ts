export const DASHBOARD_LANGUAGE_STORAGE_KEY = "openhive.dashboard.language";
export const DASHBOARD_LANGUAGE_CHANGED_EVENT = "openhive:dashboard-language-changed";

export type DashboardLanguageCode = "en" | "zh-CN";
export type DashboardLanguagePreference = DashboardLanguageCode | "system";
export type DashboardLanguageSource = "explicit" | "browser" | "fallback";
export type DashboardTranslationKey =
  | "app.account"
  | "app.admin"
  | "app.currentSection"
  | "app.manage"
  | "app.operate"
  | "app.personal"
  | "app.platform"
  | "app.pm"
  | "app.signOut"
  | "app.signingOut"
  | "app.sidebarCollapse"
  | "app.sidebarExpand"
  | "projects.active"
  | "projects.activeAgents"
  | "projects.afterCreationFootnote"
  | "projects.afterProjectCreation"
  | "projects.cancel"
  | "projects.createProject"
  | "projects.creating"
  | "projects.currentHealth"
  | "projects.emptyDescription"
  | "projects.emptyTitle"
  | "projects.filterKeeperActive"
  | "projects.filterKeeperAll"
  | "projects.filterKeeperNeedsSetup"
  | "projects.filterStatusActive"
  | "projects.filterStatusAll"
  | "projects.filterStatusArchived"
  | "projects.filterStatusPaused"
  | "projects.healthy"
  | "projects.healthyPlatform"
  | "projects.keywords"
  | "projects.keywordsPlaceholder"
  | "projects.kicker"
  | "projects.modalDescription"
  | "projects.modalTitle"
  | "projects.needAttention"
  | "projects.needsReview"
  | "projects.negativeToday"
  | "projects.newProject"
  | "projects.noMatchingDescription"
  | "projects.noMatchingTitle"
  | "projects.onboardingOneDescription"
  | "projects.onboardingOneTitle"
  | "projects.onboardingThreeDescription"
  | "projects.onboardingThreeTitle"
  | "projects.onboardingTwoDescription"
  | "projects.onboardingTwoTitle"
  | "projects.platformRequiresReview"
  | "projects.platformStatus"
  | "projects.projectName"
  | "projects.projectNamePlaceholder"
  | "projects.readyForPairing"
  | "projects.resetFilters"
  | "projects.searchPlaceholder"
  | "projects.searchProjects"
  | "projects.sectionDescription"
  | "projects.sectionKicker"
  | "projects.sectionTitle"
  | "projects.setupChecklist"
  | "projects.setupChecklistDescription"
  | "projects.sortedByRecentActivity"
  | "projects.stepOneDescription"
  | "projects.stepOneTitle"
  | "projects.stepThreeDescription"
  | "projects.stepThreeTitle"
  | "projects.stepTwoDescription"
  | "projects.stepTwoTitle"
  | "projects.subtitle"
  | "projects.template"
  | "projects.templateCustom"
  | "projects.templates"
  | "projects.title"
  | "route.admin"
  | "route.adminSubtitle"
  | "route.audit"
  | "route.auditSubtitle"
  | "route.dashboard"
  | "route.dashboardSubtitle"
  | "route.extensions"
  | "route.extensionsSubtitle"
  | "route.localChat"
  | "route.localChatSubtitle"
  | "route.projectWorkspace"
  | "route.projectWorkspaceSubtitle"
  | "route.projects"
  | "route.projectsSubtitle"
  | "route.settings"
  | "route.settingsSubtitle"
  | "route.usage"
  | "route.usageSubtitle"
  | "settings.account"
  | "settings.accountDescription"
  | "settings.accountScopeBadge"
  | "settings.accountScopeDescription"
  | "settings.accountScopeTitle"
  | "settings.authScopeBadge"
  | "settings.authScopeDescription"
  | "settings.authScopeTitle"
  | "settings.changePassword"
  | "settings.changingPassword"
  | "settings.confirmPassword"
  | "settings.currentPassword"
  | "settings.displayLanguage"
  | "settings.effectiveLanguage"
  | "settings.kicker"
  | "settings.languageDescription"
  | "settings.languageTitle"
  | "settings.loading"
  | "settings.newPassword"
  | "settings.newPasswordHelper"
  | "settings.notes"
  | "settings.passwordChanged"
  | "settings.passwordFootnote"
  | "settings.preferenceSource"
  | "settings.preferences"
  | "settings.saveLanguagePreference"
  | "settings.scopeTitle"
  | "settings.subtitle"
  | "settings.title";

export type ResolvedDashboardLanguage = {
  preference: DashboardLanguagePreference;
  effective: DashboardLanguageCode;
  source: DashboardLanguageSource;
};

const DASHBOARD_LANGUAGE_LABELS: Record<DashboardLanguageCode, Record<DashboardLanguagePreference, string>> = {
  en: {
    system: "Use browser default",
    en: "English",
    "zh-CN": "Simplified Chinese",
  },
  "zh-CN": {
    system: "跟随浏览器默认语言",
    en: "英语",
    "zh-CN": "简体中文",
  },
};

const DASHBOARD_LANGUAGE_SOURCE_LABELS: Record<DashboardLanguageCode, Record<DashboardLanguageSource, string>> = {
  en: {
    explicit: "Saved preference",
    browser: "Browser default",
    fallback: "English fallback",
  },
  "zh-CN": {
    explicit: "已保存偏好",
    browser: "浏览器默认值",
    fallback: "英文回退",
  },
};

const DASHBOARD_MESSAGES: Record<DashboardLanguageCode, Record<DashboardTranslationKey, string>> = {
  en: {
    "app.account": "Account",
    "app.admin": "Admin",
    "app.currentSection": "Current section",
    "app.manage": "Manage",
    "app.operate": "Operate",
    "app.personal": "Personal",
    "app.platform": "OpenHive Platform",
    "app.pm": "PM",
    "app.signOut": "Sign out",
    "app.signingOut": "Signing out...",
    "app.sidebarCollapse": "Collapse sidebar",
    "app.sidebarExpand": "Expand sidebar",
    "projects.active": "active",
    "projects.activeAgents": "Active agents",
    "projects.afterCreationFootnote": "After creation, the project opens directly in its setup view.",
    "projects.afterProjectCreation": "After project creation",
    "projects.cancel": "Cancel",
    "projects.createProject": "Create project",
    "projects.creating": "Creating...",
    "projects.currentHealth": "Current health",
    "projects.emptyDescription": "Create a project to configure channels, review activity, and open project modules.",
    "projects.emptyTitle": "Create your first project",
    "projects.filterKeeperActive": "Keeper: active",
    "projects.filterKeeperAll": "Keeper: all",
    "projects.filterKeeperNeedsSetup": "Keeper: needs setup",
    "projects.filterStatusActive": "Status: active",
    "projects.filterStatusAll": "Status: all",
    "projects.filterStatusArchived": "Status: archived",
    "projects.filterStatusPaused": "Status: paused",
    "projects.healthy": "Healthy",
    "projects.healthyPlatform": "Healthy platform",
    "projects.keywords": "Keywords",
    "projects.keywordsPlaceholder": "launch issue, regression, escalation",
    "projects.kicker": "Projects",
    "projects.modalDescription": "Create a project for settings, sessions, runs, and ongoing operations.",
    "projects.modalTitle": "New Project",
    "projects.needAttention": "need attention",
    "projects.needsReview": "Needs review",
    "projects.negativeToday": "Negative today",
    "projects.newProject": "New project",
    "projects.noMatchingDescription": "No projects match the current search or filter state. Clear the filters to get back to the full operations list.",
    "projects.noMatchingTitle": "No matching projects",
    "projects.onboardingOneDescription": "Set the project name and confirm the initial project details.",
    "projects.onboardingOneTitle": "Name the project",
    "projects.onboardingThreeDescription": "Add external messaging channels when the project is ready for broader use.",
    "projects.onboardingThreeTitle": "Configure Feishu when needed",
    "projects.onboardingTwoDescription": "Start a Keeper conversation and open a Scout room for initial validation.",
    "projects.onboardingTwoTitle": "Open Local Chat",
    "projects.platformRequiresReview": "Platform requires review",
    "projects.platformStatus": "Platform status",
    "projects.projectName": "Project name",
    "projects.projectNamePlaceholder": "Release Sentinel",
    "projects.readyForPairing": "Ready for pairing",
    "projects.resetFilters": "Reset filters",
    "projects.searchPlaceholder": "Search project name or project ID",
    "projects.searchProjects": "Search projects",
    "projects.sectionDescription": "Review setup status, compare activity, and open project modules from one operations list.",
    "projects.sectionKicker": "Projects",
    "projects.sectionTitle": "All projects",
    "projects.setupChecklist": "Setup checklist",
    "projects.setupChecklistDescription": "Use this checklist to move a new project from creation to active operations.",
    "projects.sortedByRecentActivity": "Sorted by recent activity",
    "projects.stepOneDescription": "Set the project name, verify ownership, and check the initial project state.",
    "projects.stepOneTitle": "Confirm project basics",
    "projects.stepThreeDescription": "Generate the project-specific pairing command and complete the Keeper connection.",
    "projects.stepThreeTitle": "Pair Keeper",
    "projects.stepTwoDescription": "Open project settings, add Feishu channels if needed, and designate one Keeper channel.",
    "projects.stepTwoTitle": "Configure channels",
    "projects.subtitle": "Create projects, monitor setup status, and open project modules.",
    "projects.template": "Template",
    "projects.templateCustom": "Custom - start from scratch",
    "projects.templates": "Templates",
    "projects.title": "Projects",
    "route.admin": "Admin",
    "route.adminSubtitle": "Operate platform-level users, admission, and Queen monitor workflows.",
    "route.audit": "Audit",
    "route.auditSubtitle": "Inspect project and platform history with one operational record view.",
    "route.dashboard": "Dashboard",
    "route.dashboardSubtitle": "Authenticated management console for OpenHive platform operations.",
    "route.extensions": "Extensions",
    "route.extensionsSubtitle": "Review catalog sources, installed packages, and capability expansion paths.",
    "route.localChat": "Local Chat",
    "route.localChatSubtitle": "Zero-dependency Keeper and Scout collaboration inside the dashboard.",
    "route.projectWorkspace": "Project Workspace",
    "route.projectWorkspaceSubtitle": "Project agents, sessions, prompt review, runs, and setup flows.",
    "route.projects": "Projects",
    "route.projectsSubtitle": "Create, inspect, and operate project workspaces from one shared console.",
    "route.settings": "Settings",
    "route.settingsSubtitle": "Manage account-level preferences and security defaults.",
    "route.usage": "Usage",
    "route.usageSubtitle": "Track token usage and cost-adjacent operational signals.",
    "settings.account": "Account",
    "settings.accountDescription": "Password changes are account-level only in the current dashboard.",
    "settings.accountScopeBadge": "Account",
    "settings.accountScopeDescription": "Organization defaults and project controls live elsewhere in the real dashboard.",
    "settings.accountScopeTitle": "No workspace-wide controls here",
    "settings.authScopeBadge": "Auth",
    "settings.authScopeDescription": "Account settings stay focused on user security, not platform configuration.",
    "settings.authScopeTitle": "Cookie-based session",
    "settings.changePassword": "Change password",
    "settings.changingPassword": "Changing password...",
    "settings.confirmPassword": "Confirm new password",
    "settings.currentPassword": "Current password",
    "settings.displayLanguage": "Display language",
    "settings.effectiveLanguage": "Effective language",
    "settings.kicker": "Settings",
    "settings.languageDescription": "Choose the dashboard language for this browser.",
    "settings.languageTitle": "Language",
    "settings.loading": "Loading settings...",
    "settings.newPassword": "New password",
    "settings.newPasswordHelper": "Use at least 8 characters.",
    "settings.notes": "Notes",
    "settings.passwordChanged": "Password changed successfully.",
    "settings.passwordFootnote": "This updates the password for your dashboard sign-in only.",
    "settings.preferenceSource": "Preference source",
    "settings.preferences": "Preferences",
    "settings.saveLanguagePreference": "Save language preference",
    "settings.scopeTitle": "Current scope",
    "settings.subtitle": "Account-level security settings for the currently signed-in dashboard user.",
    "settings.title": "Settings",
  },
  "zh-CN": {
    "app.account": "账户",
    "app.admin": "管理",
    "app.currentSection": "当前模块",
    "app.manage": "管理",
    "app.operate": "运营",
    "app.personal": "个人",
    "app.platform": "OpenHive 平台",
    "app.pm": "PM",
    "app.signOut": "退出登录",
    "app.signingOut": "正在退出...",
    "app.sidebarCollapse": "收起侧边栏",
    "app.sidebarExpand": "展开侧边栏",
    "projects.active": "活跃",
    "projects.activeAgents": "活跃 Agent",
    "projects.afterCreationFootnote": "创建完成后，项目会直接打开到初始设置视图。",
    "projects.afterProjectCreation": "创建项目后",
    "projects.cancel": "取消",
    "projects.createProject": "创建项目",
    "projects.creating": "创建中...",
    "projects.currentHealth": "当前健康度",
    "projects.emptyDescription": "创建项目后即可配置渠道、查看活动并打开项目模块。",
    "projects.emptyTitle": "创建你的第一个项目",
    "projects.filterKeeperActive": "Keeper：活跃",
    "projects.filterKeeperAll": "Keeper：全部",
    "projects.filterKeeperNeedsSetup": "Keeper：待设置",
    "projects.filterStatusActive": "状态：活跃",
    "projects.filterStatusAll": "状态：全部",
    "projects.filterStatusArchived": "状态：已归档",
    "projects.filterStatusPaused": "状态：暂停",
    "projects.healthy": "健康",
    "projects.healthyPlatform": "平台状态健康",
    "projects.keywords": "关键词",
    "projects.keywordsPlaceholder": "上线问题、回归、升级",
    "projects.kicker": "项目",
    "projects.modalDescription": "为设置、会话、运行记录和持续运营创建一个项目。",
    "projects.modalTitle": "新建项目",
    "projects.needAttention": "需要关注",
    "projects.needsReview": "需要检查",
    "projects.negativeToday": "今日负向反馈",
    "projects.newProject": "新建项目",
    "projects.noMatchingDescription": "当前搜索或筛选条件下没有匹配项目。清除筛选即可回到完整运营列表。",
    "projects.noMatchingTitle": "没有匹配的项目",
    "projects.onboardingOneDescription": "设置项目名称并确认初始项目信息。",
    "projects.onboardingOneTitle": "命名项目",
    "projects.onboardingThreeDescription": "项目准备扩展时，再接入外部消息渠道。",
    "projects.onboardingThreeTitle": "按需配置飞书",
    "projects.onboardingTwoDescription": "先发起 Keeper 对话，再打开一个 Scout 房间进行初始验证。",
    "projects.onboardingTwoTitle": "打开本地聊天",
    "projects.platformRequiresReview": "平台需要检查",
    "projects.platformStatus": "平台状态",
    "projects.projectName": "项目名称",
    "projects.projectNamePlaceholder": "发布哨兵",
    "projects.readyForPairing": "可配对项目",
    "projects.resetFilters": "重置筛选",
    "projects.searchPlaceholder": "搜索项目名称或项目 ID",
    "projects.searchProjects": "搜索项目",
    "projects.sectionDescription": "在一张运营列表里查看设置状态、比较活动并打开项目模块。",
    "projects.sectionKicker": "项目",
    "projects.sectionTitle": "全部项目",
    "projects.setupChecklist": "设置清单",
    "projects.setupChecklistDescription": "用这份清单把新项目从创建推进到活跃运营。",
    "projects.sortedByRecentActivity": "按最近活动排序",
    "projects.stepOneDescription": "设置项目名称、确认负责人并检查初始状态。",
    "projects.stepOneTitle": "确认项目基础信息",
    "projects.stepThreeDescription": "生成项目专属配对命令并完成 Keeper 连接。",
    "projects.stepThreeTitle": "配对 Keeper",
    "projects.stepTwoDescription": "打开项目设置，按需添加飞书渠道，并指定一个 Keeper 渠道。",
    "projects.stepTwoTitle": "配置渠道",
    "projects.subtitle": "创建项目、监控设置状态并打开项目模块。",
    "projects.template": "模板",
    "projects.templateCustom": "自定义 - 从空白开始",
    "projects.templates": "模板",
    "projects.title": "项目",
    "route.admin": "管理",
    "route.adminSubtitle": "运营平台级用户、准入流程和 Queen 监控工作流。",
    "route.audit": "审计",
    "route.auditSubtitle": "用统一的运营记录视图检查项目与平台历史。",
    "route.dashboard": "控制台",
    "route.dashboardSubtitle": "OpenHive 平台运营的认证管理控制台。",
    "route.extensions": "扩展",
    "route.extensionsSubtitle": "查看目录源、已安装包和能力扩展路径。",
    "route.localChat": "本地聊天",
    "route.localChatSubtitle": "在控制台内完成零依赖的 Keeper 与 Scout 协作。",
    "route.projectWorkspace": "项目工作台",
    "route.projectWorkspaceSubtitle": "项目 Agent、会话、提示词评审、运行记录和设置流程。",
    "route.projects": "项目",
    "route.projectsSubtitle": "在一个共享控制台中创建、检查并运营项目工作台。",
    "route.settings": "设置",
    "route.settingsSubtitle": "管理账户级偏好与安全默认值。",
    "route.usage": "用量",
    "route.usageSubtitle": "跟踪 token 用量和相关运营信号。",
    "settings.account": "账户",
    "settings.accountDescription": "当前控制台里的密码变更仅作用于账户级别。",
    "settings.accountScopeBadge": "账户",
    "settings.accountScopeDescription": "组织默认值和项目级控制项位于实际控制台的其他位置。",
    "settings.accountScopeTitle": "这里没有全局工作区控制项",
    "settings.authScopeBadge": "认证",
    "settings.authScopeDescription": "账户设置只聚焦用户安全，不负责平台配置。",
    "settings.authScopeTitle": "基于 Cookie 的会话",
    "settings.changePassword": "修改密码",
    "settings.changingPassword": "修改中...",
    "settings.confirmPassword": "确认新密码",
    "settings.currentPassword": "当前密码",
    "settings.displayLanguage": "显示语言",
    "settings.effectiveLanguage": "生效语言",
    "settings.kicker": "设置",
    "settings.languageDescription": "为当前浏览器选择控制台语言。",
    "settings.languageTitle": "语言",
    "settings.loading": "正在加载设置...",
    "settings.newPassword": "新密码",
    "settings.newPasswordHelper": "至少使用 8 个字符。",
    "settings.notes": "说明",
    "settings.passwordChanged": "密码修改成功。",
    "settings.passwordFootnote": "这里只会更新当前控制台登录的账户密码。",
    "settings.preferenceSource": "偏好来源",
    "settings.preferences": "偏好设置",
    "settings.saveLanguagePreference": "保存语言偏好",
    "settings.scopeTitle": "当前范围",
    "settings.subtitle": "当前登录控制台用户的账户级安全设置。",
    "settings.title": "设置",
  },
};

export const DASHBOARD_LANGUAGE_OPTIONS = [
  { value: "system" as const },
  { value: "en" as const },
  { value: "zh-CN" as const },
] as const;

export function readDashboardLanguagePreference(storage: Pick<Storage, "getItem">): DashboardLanguagePreference {
  const storedValue = storage.getItem(DASHBOARD_LANGUAGE_STORAGE_KEY);
  return parseDashboardLanguagePreference(storedValue);
}

export function writeDashboardLanguagePreference(
  storage: Pick<Storage, "setItem" | "removeItem">,
  preference: DashboardLanguagePreference,
): void {
  if (preference === "system") {
    storage.removeItem(DASHBOARD_LANGUAGE_STORAGE_KEY);
    return;
  }

  storage.setItem(DASHBOARD_LANGUAGE_STORAGE_KEY, preference);
}

export function dispatchDashboardLanguageChanged(target: Pick<Window, "dispatchEvent">): void {
  target.dispatchEvent(new Event(DASHBOARD_LANGUAGE_CHANGED_EVENT));
}

export function resolveDashboardLanguage(
  preference: DashboardLanguagePreference,
  browserLanguages: readonly string[],
): ResolvedDashboardLanguage {
  if (preference !== "system") {
    return {
      preference,
      effective: preference,
      source: "explicit",
    };
  }

  const browserLanguage = pickSupportedDashboardLanguage(browserLanguages);
  if (browserLanguage) {
    return {
      preference,
      effective: browserLanguage,
      source: "browser",
    };
  }

  return {
    preference,
    effective: "en",
    source: "fallback",
  };
}

export function getDashboardLanguageLabel(language: DashboardLanguagePreference): string {
  return getDashboardLanguageLabelForUi(language, "en");
}

export function getDashboardLanguageSourceLabel(source: DashboardLanguageSource): string {
  return getDashboardLanguageSourceLabelForUi(source, "en");
}

export function getDashboardLanguageLabelForUi(
  language: DashboardLanguagePreference,
  uiLanguage: DashboardLanguageCode,
): string {
  return DASHBOARD_LANGUAGE_LABELS[uiLanguage][language];
}

export function getDashboardLanguageSourceLabelForUi(
  source: DashboardLanguageSource,
  uiLanguage: DashboardLanguageCode,
): string {
  return DASHBOARD_LANGUAGE_SOURCE_LABELS[uiLanguage][source];
}

export function translateDashboardText(language: DashboardLanguageCode, key: DashboardTranslationKey): string {
  return DASHBOARD_MESSAGES[language][key];
}

export function applyDashboardLanguageToDocument(root: HTMLElement, resolved: ResolvedDashboardLanguage): void {
  root.lang = resolved.effective;
  root.dataset.dashboardLanguage = resolved.effective;
  root.dataset.dashboardLanguageSource = resolved.source;
}

function pickSupportedDashboardLanguage(browserLanguages: readonly string[]): DashboardLanguageCode | null {
  for (const language of browserLanguages) {
    const normalized = normalizeDashboardLanguageCode(language);
    if (normalized) {
      return normalized;
    }
  }

  return null;
}

function parseDashboardLanguagePreference(value: string | null): DashboardLanguagePreference {
  if (value === "en" || value === "zh-CN") {
    return value;
  }

  return "system";
}

function normalizeDashboardLanguageCode(language: string): DashboardLanguageCode | null {
  const normalized = language.toLowerCase();

  if (normalized.startsWith("zh")) {
    return "zh-CN";
  }

  if (normalized.startsWith("en")) {
    return "en";
  }

  return null;
}
