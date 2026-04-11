const navPage = document.body.dataset.page;
const pageProjectId = new URLSearchParams(window.location.search).get("project") || document.body.dataset.projectId || "release-sentinel";
const SIDEBAR_STORAGE_KEY = "openhive_v21_sidebar_collapsed";
const RECENT_PROJECT_STORAGE_KEY = "openhive_v21_recent_project";
const LANGUAGE_STORAGE_KEY = "openhive_v21_language";
const LANGUAGE_OPTIONS = [
  { code: "en", shortLabel: "EN" },
  { code: "zh", shortLabel: "中" },
];

const I18N = {
  en: {
    "lang.en": "EN",
    "lang.zh": "中",
    "lang.enLabel": "English",
    "lang.zhLabel": "Chinese (Simplified)",
    "lang.selector": "Language",
    "lang.menuAria": "Choose language",
    "sidebar.operate": "Operate",
    "sidebar.manage": "Manage",
    "sidebar.projects": "Projects",
    "sidebar.usage": "Usage",
    "sidebar.audit": "Audit",
    "sidebar.settings": "Settings",
    "sidebar.admin": "Admin",
    "sidebar.noteTitle": "Aligned modules",
    "sidebar.noteBody": "This prototype now mirrors the current dashboard module set: Projects, project workspace, Usage, Audit, Settings, and Admin.",
    "sidebar.expand": "Expand sidebar",
    "sidebar.collapse": "Collapse sidebar",
    "workspace.personal": "Personal",
    "workspace.platform": "OpenHive Platform",
    "appnav.dashboard": "Dashboard",
    "appnav.docs": "API Docs",
    "common.projects": "Projects",
    "common.usage": "Usage",
    "common.audit": "Audit",
    "common.settings": "Settings",
    "common.admin": "Admin",
    "common.project": "Project",
    "common.signals": "Signals",
    "common.setup": "Setup",
    "common.activity": "Activity",
    "common.actions": "Actions",
    "common.search": "Search",
    "common.sortedRecent": "Sorted by recent activity",
    "common.statusAll": "Status: all",
    "common.keeperAll": "Keeper: all",
    "common.open": "Open",
    "common.cancel": "Cancel",
    "common.createProject": "Create Project",
    "common.templates": "Templates",
    "common.exportCsv": "Export CSV",
    "common.refresh": "Refresh",
    "common.previous": "Previous",
    "common.next": "Next",
    "common.currentProject": "Current project",
    "common.healthy": "Healthy",
    "common.logged": "Logged",
    "common.review": "Review",
    "common.tracked": "Tracked",
    "common.pending": "Pending",
    "common.approved": "Approved",
    "common.yes": "true",
    "common.no": "false",
    "common.visibleRange": "Visible range",
    "common.allAgents": "All agents",
    "status.active": "active",
    "status.needsSetup": "needs_setup",
    "status.healthy": "Healthy",
    "status.needsReview": "Needs review",
    "status.scaling": "Scaling",
    "page.projects.title": "Projects",
    "page.projects.subtitle": "Create project workspaces, monitor setup status, and open project-specific modules.",
    "page.projects.platformStatus": "Platform status",
    "page.projects.platformHealthy": "Healthy platform",
    "page.projects.platformCopy": "DB healthy, Keeper and Scout runtimes online, and 3 project workspaces available.",
    "page.projects.templates": "Templates",
    "page.projects.newProject": "New project",
    "page.projects.modalTitle": "Create Project",
    "page.projects.modalCopy": "Mock the real create-project flow with template, project_name, and optional keywords.",
    "page.projects.template": "Template",
    "page.projects.keywords": "Keywords",
    "page.projects.templateCustom": "Custom - start from scratch",
    "page.projects.templateRelease": "Release monitoring",
    "page.projects.templateSupport": "Customer success",
    "page.projects.templateVip": "Executive operations",
    "page.projects.modalPlaceholderName": "e.g. Xiaomi Auto Sentiment Monitor",
    "page.projects.modalPlaceholderKeywords": "e.g. brake failure, quality issue, recall",
    "page.projectDetail.title": "Project workspace",
    "page.projectDetail.subtitle": "Project setup, Keeper pairing, runtime activity, prompt review, settings, and usage.",
    "page.projectDetail.openAudit": "Open audit",
    "page.projectDetail.pairKeeper": "Pair Keeper",
    "page.projectDetail.promptReview": "Prompt Review",
    "page.audit.title": "Audit Log",
    "page.audit.subtitle": "Review project changes and platform-level events from one dedicated governance surface.",
    "page.audit.projectScope": "Project scope",
    "page.audit.platformScope": "Platform scope",
    "page.audit.review": "Audit review",
    "page.audit.changeRecords": "Change records",
    "page.audit.reviewCopy": "Review project and platform change records with the same field structure used by the audit API.",
    "page.audit.newestFirst": "Newest first",
    "page.audit.records": "Audit records",
    "page.audit.recordsCopy": "Project scope and platform scope share the same review workflow, fields, and audit inspector.",
    "page.usage.title": "Usage",
    "page.usage.subtitle": "Cross-project token usage, model mix, and project-level breakdown across the current account.",
    "page.usage.overview": "Usage overview",
    "page.usage.accountScope": "Account scope",
    "page.usage.accountCopy": "Daily usage by model, project breakdown, and token totals for the current account.",
    "page.usage.daily": "Daily usage by model",
    "page.usage.breakdown": "Project Breakdown",
    "page.settings.title": "Settings",
    "page.settings.subtitle": "Account-level security settings for the currently signed-in dashboard user.",
    "page.settings.account": "Account",
    "page.settings.signedInAs": "Signed in as",
    "page.settings.passwordCopy": "Password changes are account-level only in the current dashboard.",
    "page.settings.currentPassword": "Current password",
    "page.settings.newPassword": "New password",
    "page.settings.confirmPassword": "Confirm new password",
    "page.settings.changePassword": "Change password",
    "page.settings.preferences": "Preferences",
    "page.settings.language": "Language",
    "page.settings.languageCopy": "Choose the dashboard language for this browser.",
    "page.settings.languageField": "Display language",
    "page.settings.languageHint": "On first visit we default to your browser language. After you choose one, we keep that preference here.",
    "page.settings.notes": "Notes",
    "page.settings.currentScope": "Current scope",
    "page.settings.noWorkspaceControls": "No workspace-wide controls here",
    "page.settings.noWorkspaceControlsCopy": "Organization defaults and project controls live elsewhere in the real dashboard.",
    "page.settings.cookieSession": "Cookie-based session",
    "page.settings.cookieSessionCopy": "Account settings stay focused on user security, not platform configuration.",
    "page.admin.title": "Admin",
    "page.admin.subtitle": "Queen Monitor, Authorized Users, Invite Codes, pending activation, and Feishu binding overrides.",
    "page.admin.openPlatformAudit": "Open platform audit",
    "page.admin.platformAudit": "Platform audit",
    "page.admin.overview": "Admin overview",
    "page.admin.platformControls": "Platform controls",
    "page.admin.overviewCopy": "Queen monitoring, admission controls, and user activation remain together in one compact admin surface.",
    "page.admin.platformMonitor": "Platform monitor",
    "page.admin.queenMonitor": "Queen Monitor",
    "page.admin.queenCopy": "Admins verify Queen heartbeat health, recent runs, and linked platform audit events from this page.",
    "projects.allProjects": "All projects",
    "projects.copy": "The current dashboard keeps creation, setup progress, and project entry points inside a single operations list.",
    "projects.searchPlaceholder": "Search project_name or project_id",
    "projects.readyForPairing": "ready_for_pairing",
    "projects.activeAgents": "active_agents",
    "projects.negativeToday": "negative_today",
    "projects.flagged": "{count} flagged",
    "projects.pendingReview": "{count} pending review",
    "projects.keeperPairing": "Keeper pairing",
    "projects.keeperChannel": "Keeper channel",
    "projects.channelsScouts": "{channels} channels, {scouts} scouts",
    "projects.activeAgentsCount": "{count} active agents",
    "projects.platformStatus": "Platform status",
    "projects.currentHealth": "Current health",
    "projects.createProject": "Create project",
    "projects.newProjectPattern": "New project pattern",
    "projects.newProjectCopy": "The real dashboard opens a modal with template, project_name, and optional keywords.",
    "projects.setupFlow": "Setup flow",
    "projects.whatTeamsDoNext": "What real teams do next",
    "projects.noticeCreated": "Created mock project {name}. In the real dashboard you would land on the new project's setup flow.",
    "projects.successCreated": "Mock project {name} created.",
    "projects.step1Title": "Name the project",
    "projects.step1Copy": "Create the workspace that owns project_name, project_id, runs, sessions, and audit history.",
    "projects.step2Title": "Open Feishu Settings",
    "projects.step2Copy": "Configure project Feishu channels and designate exactly one Keeper channel.",
    "projects.step3Title": "Pair with Keeper",
    "projects.step3Copy": "Generate the project-specific pair command and send it to the Keeper bot.",
    "project.overview": "Overview",
    "project.sessions": "Sessions",
    "project.runs": "Runs",
    "project.prompts": "Prompt Review",
    "project.settings": "Project Settings",
    "project.usage": "Usage",
    "project.currentSection": "Current section {section}",
    "usage.windowDays": "{days} days",
    "usage.lastDays": "Last {days} days",
    "usage.projects": "projects",
    "usage.models": "models",
    "audit.selectedEvent": "Selected event",
    "audit.nextAction": "Next action",
    "audit.reviewInContext": "Review in context",
    "audit.openChangeDetail": "Open change detail",
    "audit.openChangeDetailCopy": "Inspect the diff, approvals, and related project context.",
    "audit.traceActivity": "Trace linked activity",
    "audit.traceActivityCopy": "Follow this event into runs, sessions, or project settings.",
    "audit.showing": "Showing {from}-{to} of {total}",
    "settings.fillAll": "Please fill in all password fields.",
    "settings.passwordMismatch": "New passwords do not match.",
    "settings.passwordShort": "New password must be at least 8 characters.",
    "settings.passwordChanged": "Password changed successfully in this mock prototype."
  },
  zh: {
    "lang.en": "EN",
    "lang.zh": "中",
    "lang.enLabel": "English",
    "lang.zhLabel": "简体中文",
    "lang.selector": "语言",
    "lang.menuAria": "选择语言",
    "sidebar.operate": "运行",
    "sidebar.manage": "管理",
    "sidebar.projects": "项目",
    "sidebar.usage": "用量",
    "sidebar.audit": "审计",
    "sidebar.settings": "设置",
    "sidebar.admin": "管理后台",
    "sidebar.noteTitle": "对齐的模块",
    "sidebar.noteBody": "这个原型已经与当前管理后台的模块集合对齐：Projects、项目工作区、Usage、Audit、Settings 与 Admin。",
    "sidebar.expand": "展开侧边栏",
    "sidebar.collapse": "收起侧边栏",
    "workspace.personal": "个人",
    "workspace.platform": "OpenHive 平台",
    "appnav.dashboard": "控制台",
    "appnav.docs": "API 文档",
    "common.projects": "项目",
    "common.usage": "用量",
    "common.audit": "审计",
    "common.settings": "设置",
    "common.admin": "管理后台",
    "common.project": "项目",
    "common.signals": "信号",
    "common.setup": "配置",
    "common.activity": "活动",
    "common.actions": "操作",
    "common.search": "搜索",
    "common.sortedRecent": "按最近活动排序",
    "common.statusAll": "状态：全部",
    "common.keeperAll": "Keeper：全部",
    "common.open": "打开",
    "common.cancel": "取消",
    "common.createProject": "创建项目",
    "common.templates": "模板",
    "common.exportCsv": "导出 CSV",
    "common.refresh": "刷新",
    "common.previous": "上一页",
    "common.next": "下一页",
    "common.currentProject": "当前项目",
    "common.healthy": "健康",
    "common.logged": "已记录",
    "common.review": "待复核",
    "common.tracked": "已跟踪",
    "common.pending": "待处理",
    "common.approved": "已批准",
    "common.yes": "是",
    "common.no": "否",
    "common.visibleRange": "当前范围",
    "common.allAgents": "全部 Agent",
    "status.active": "已启用",
    "status.needsSetup": "待配置",
    "status.healthy": "健康",
    "status.needsReview": "需要复核",
    "status.scaling": "扩展中",
    "page.projects.title": "项目",
    "page.projects.subtitle": "创建项目工作区，监控配置状态，并进入各项目模块。",
    "page.projects.platformStatus": "平台状态",
    "page.projects.platformHealthy": "平台健康",
    "page.projects.platformCopy": "数据库正常，Keeper 与 Scout 运行在线，当前共有 3 个项目工作区可用。",
    "page.projects.templates": "模板",
    "page.projects.newProject": "新建项目",
    "page.projects.modalTitle": "创建项目",
    "page.projects.modalCopy": "模拟真实的创建项目流程，包括模板、project_name 与可选关键词。",
    "page.projects.template": "模板",
    "page.projects.keywords": "关键词",
    "page.projects.templateCustom": "自定义 - 从零开始",
    "page.projects.templateRelease": "发布监控",
    "page.projects.templateSupport": "客户成功",
    "page.projects.templateVip": "高管运营",
    "page.projects.modalPlaceholderName": "例如：小米汽车舆情监控",
    "page.projects.modalPlaceholderKeywords": "例如：刹车失灵、质量问题、召回",
    "page.projectDetail.title": "项目工作区",
    "page.projectDetail.subtitle": "项目配置、Keeper 配对、运行活动、Prompt Review、设置与用量。",
    "page.projectDetail.openAudit": "打开审计",
    "page.projectDetail.pairKeeper": "配对 Keeper",
    "page.projectDetail.promptReview": "Prompt Review",
    "page.audit.title": "审计日志",
    "page.audit.subtitle": "在一个独立的治理视图中审查项目变更和平台级事件。",
    "page.audit.projectScope": "项目范围",
    "page.audit.platformScope": "平台范围",
    "page.audit.review": "审计复核",
    "page.audit.changeRecords": "变更记录",
    "page.audit.reviewCopy": "用与审计 API 一致的字段结构来审查项目与平台变更记录。",
    "page.audit.newestFirst": "最新优先",
    "page.audit.records": "审计记录",
    "page.audit.recordsCopy": "项目范围与平台范围共用同一套复核流程、字段与审计检查面板。",
    "page.usage.title": "用量",
    "page.usage.subtitle": "查看当前账号下跨项目 Token 用量、模型占比与项目级拆分。",
    "page.usage.overview": "用量概览",
    "page.usage.accountScope": "账号范围",
    "page.usage.accountCopy": "查看当前账号的按模型日用量、项目拆分与 Token 总量。",
    "page.usage.daily": "按模型的日用量",
    "page.usage.breakdown": "项目拆分",
    "page.settings.title": "设置",
    "page.settings.subtitle": "当前已登录后台用户的账户级安全设置。",
    "page.settings.account": "账户",
    "page.settings.signedInAs": "当前登录为",
    "page.settings.passwordCopy": "在当前后台里，密码修改仅作用于账户级别。",
    "page.settings.currentPassword": "当前密码",
    "page.settings.newPassword": "新密码",
    "page.settings.confirmPassword": "确认新密码",
    "page.settings.changePassword": "修改密码",
    "page.settings.preferences": "偏好设置",
    "page.settings.language": "语言",
    "page.settings.languageCopy": "选择这个浏览器里的后台显示语言。",
    "page.settings.languageField": "显示语言",
    "page.settings.languageHint": "首次访问会优先使用浏览器语言；你手动选择后，我们会在这里保留这个偏好。",
    "page.settings.notes": "说明",
    "page.settings.currentScope": "当前范围",
    "page.settings.noWorkspaceControls": "这里没有工作区级控制项",
    "page.settings.noWorkspaceControlsCopy": "组织级默认值和项目控制项在真实后台的其他位置。",
    "page.settings.cookieSession": "Cookie 会话",
    "page.settings.cookieSessionCopy": "账户设置只关注用户安全，不处理平台配置。",
    "page.admin.title": "管理后台",
    "page.admin.subtitle": "Queen 监控、授权用户、邀请码、待激活状态以及飞书绑定覆盖项。",
    "page.admin.openPlatformAudit": "打开平台审计",
    "page.admin.platformAudit": "平台审计",
    "page.admin.overview": "管理概览",
    "page.admin.platformControls": "平台控制项",
    "page.admin.overviewCopy": "Queen 监控、准入控制与用户激活集中在一个紧凑的管理视图中。",
    "page.admin.platformMonitor": "平台监控",
    "page.admin.queenMonitor": "Queen 监控",
    "page.admin.queenCopy": "管理员可在此页核查 Queen 心跳健康、最近运行以及关联的平台审计事件。",
    "projects.allProjects": "全部项目",
    "projects.copy": "当前后台将创建、配置进度与项目入口统一放在一个操作列表中。",
    "projects.searchPlaceholder": "搜索 project_name 或 project_id",
    "projects.readyForPairing": "待配对",
    "projects.activeAgents": "活跃 Agent",
    "projects.negativeToday": "今日负向",
    "projects.flagged": "{count} 条标记",
    "projects.pendingReview": "{count} 条待复核",
    "projects.keeperPairing": "Keeper 已配对",
    "projects.keeperChannel": "Keeper 通道",
    "projects.channelsScouts": "{channels} 个通道，{scouts} 个 Scout",
    "projects.activeAgentsCount": "{count} 个活跃 Agent",
    "projects.platformStatus": "平台状态",
    "projects.currentHealth": "当前健康度",
    "projects.createProject": "创建项目",
    "projects.newProjectPattern": "新建项目模式",
    "projects.newProjectCopy": "真实后台会通过一个弹窗来录入模板、project_name 和可选关键词。",
    "projects.setupFlow": "配置流程",
    "projects.whatTeamsDoNext": "真实团队下一步会做什么",
    "projects.noticeCreated": "已创建 Mock 项目 {name}。在真实后台中，你会进入新项目的配置流程。",
    "projects.successCreated": "Mock 项目 {name} 已创建。",
    "projects.step1Title": "命名项目",
    "projects.step1Copy": "创建承载 project_name、project_id、runs、sessions 与审计历史的工作区。",
    "projects.step2Title": "打开飞书设置",
    "projects.step2Copy": "配置项目飞书通道，并指定唯一的 Keeper 通道。",
    "projects.step3Title": "与 Keeper 配对",
    "projects.step3Copy": "生成项目级 pair 命令并发送给 Keeper 机器人。",
    "project.overview": "概览",
    "project.sessions": "会话",
    "project.runs": "运行",
    "project.prompts": "Prompt Review",
    "project.settings": "项目设置",
    "project.usage": "用量",
    "project.currentSection": "当前分区：{section}",
    "usage.windowDays": "{days} 天",
    "usage.lastDays": "最近 {days} 天",
    "usage.projects": "项目数",
    "usage.models": "模型数",
    "audit.selectedEvent": "当前事件",
    "audit.nextAction": "下一步",
    "audit.reviewInContext": "结合上下文复核",
    "audit.openChangeDetail": "打开变更详情",
    "audit.openChangeDetailCopy": "检查 diff、审批结果以及相关项目上下文。",
    "audit.traceActivity": "追踪关联活动",
    "audit.traceActivityCopy": "沿着该事件继续查看 runs、sessions 或项目设置。",
    "audit.showing": "显示 {from}-{to} / 共 {total}",
    "settings.fillAll": "请填写所有密码字段。",
    "settings.passwordMismatch": "两次输入的新密码不一致。",
    "settings.passwordShort": "新密码至少需要 8 个字符。",
    "settings.passwordChanged": "这个 Mock 原型中的密码已修改成功。"
  },
};

const FREE_TEXT_ZH = {
  "Release feedback monitoring for launch channels and PM escalations.": "用于发布渠道与 PM 升级的发布反馈监控。",
  "Customer-success promoter and detractor tracking with weekly transcript review.": "客户成功正负向反馈跟踪，并进行每周对话复核。",
  "Executive support flows with tighter review, routing, and security oversight.": "高管支持流程，具备更严格的复核、路由与安全监管。",
  "12 min ago": "12 分钟前",
  "29 min ago": "29 分钟前",
  "7 min ago": "7 分钟前",
  "5 min ago": "5 分钟前",
  "34 min ago": "34 分钟前",
  "1 hr ago": "1 小时前",
  "2 hr ago": "2 小时前",
  "Yesterday": "昨天",
  "Just now": "刚刚",
  "PM-facing coordinator": "面向 PM 的协调器",
  "Launch channel clustering": "发布渠道聚类",
  "Fallback spike under review": "降级峰值待复核",
  "Waiting on Keeper channel": "等待 Keeper 通道",
  "Executive issue intake": "高管问题接入",
  "Security follow-up": "安全问题跟进",
  "Detractor callbacks pending": "负向回访待处理",
  "Security queue growing": "安全队列增长中",
  "Release complaint cluster": "发布投诉聚类",
  "False positive escalation": "误判升级",
  "Candidate improves clustering but increases fallback tone.": "候选 Prompt 提升了聚类效果，但会增加 fallback 语气。",
  "Compare production and candidate wording for the escalation block.": "对比升级模块的生产版本与候选措辞。",
  "Approved yesterday after sample-by-sample review.": "昨天已在逐样本复核后批准。",
  "Guardrail fix for repeated issue bundles.": "用于重复问题集合的护栏修复。",
  "Blocked on Keeper channel setup before rollout.": "在 Keeper 通道配置完成前阻塞上线。",
  "Compare stricter routing rules for executive escalations.": "比较更严格的高管升级路由规则。",
  "Candidate reduces abrupt wording in detractor escalations.": "候选 Prompt 减少了负向升级时的生硬措辞。",
  "Review the updated empathy framing for CS follow-up.": "复核客户成功后续跟进中的共情表达更新。",
  "Project-level setup, Keeper pairing, and operational signals in one compact workspace view.": "在一个紧凑工作区视图中查看项目级配置、Keeper 配对与运营信号。",
  "Registered agents": "已注册 Agent",
  "Scout bindings": "Scout 绑定",
  "Recent signal volume": "近期信号量",
  "Needs PM attention": "需要 PM 关注",
  "Project audit highlights": "项目审计摘要",
  "Keeper and Scout conversation transcripts for": "Keeper 与 Scout 会话记录：",
  "Runtime executions for": "运行执行记录：",
  "Prompt review workspace": "Prompt Review 工作区",
  "Review queue": "复核队列",
  "Selected test": "当前测试",
  "Current approved prompt score.": "当前已批准 Prompt 的分数。",
  "New prompt under review.": "正在复核的新 Prompt。",
  "Channel setup, Keeper designation, and Scout bindings for": "用于以下项目的通道配置、Keeper 指定与 Scout 绑定：",
  "Configured channel records": "已配置通道记录",
  "Current Keeper routing": "当前 Keeper 路由",
  "Bound groups": "已绑定群组",
  "Token usage by model, agent, and session for": "以下项目按模型、Agent 与会话维度的 Token 用量：",
  "Agent Breakdown": "Agent 拆分",
  "Session Breakdown": "会话拆分",
  "Start a Keeper web chat": "发起 Keeper Web 会话",
  "The real dashboard can create dashboard-native Keeper chats in addition to Feishu private and group conversations.": "真实后台除了飞书私聊与群聊外，也可以创建后台原生的 Keeper 会话。",
  "Stored sessions": "已存储会话",
  "Runtime executions": "运行执行",
  "Review project and platform change records with the same field structure used by the audit API.": "使用与审计 API 一致的字段结构查看项目与平台变更记录。",
  "Account scope": "账号范围",
  "Platform controls": "平台控制项",
  "Queen monitoring, admission controls, and user activation remain together in one compact admin surface.": "Queen 监控、准入控制与用户激活集中展示在一个紧凑的管理面板中。",
  "Keeper web chat": "Keeper Web 会话",
  "Start a Keeper web chat": "发起 Keeper Web 会话",
  "The real dashboard can create dashboard-native Keeper chats in addition to Feishu private and group conversations.": "真实后台除飞书私聊与群聊外，也支持创建后台原生的 Keeper 会话。",
  "First message": "首条消息",
  "Session filters": "会话筛选",
  "Stored sessions": "已存储会话",
  "Source: all": "来源：全部",
  "Agent: all": "Agent：全部",
  "stored sessions": "个已存储会话",
  "Run filters": "运行筛选",
  "Runtime executions": "运行执行",
  "Status: all": "状态：全部",
  "visible runs": "条可见运行",
  "Approval and rejection decisions stay inside the dedicated prompt review workspace.": "批准与拒绝决策会保留在专用的 Prompt Review 工作区中。",
  "Setup progress": "配置进度",
  "Feishu Channels": "飞书通道",
  "Keeper channel": "Keeper 通道",
  "Scouts": "Scouts",
  "Bound groups": "已绑定群组",
  "Recent changes": "最近变更",
  "Project audit highlights": "项目审计摘要",
  "Pending feedback": "待处理反馈",
  "Needs PM attention": "需要 PM 关注",
  "Selected test": "当前测试",
  "Selected event": "当前事件",
  "Review in context": "结合上下文复核",
  "Recent heartbeat runs": "最近心跳运行",
  "Invite Codes": "邀请码",
  "Authorized Users": "授权用户",
  "Activation and Feishu binding": "激活与飞书绑定",
  "CS-facing reviewer": "面向客户成功团队的复核器",
  "Detractor clustering": "负向反馈聚类",
  "Survey import channel verified": "问卷导入通道已校验",
  "Daily survey import completed without routing errors.": "每日问卷导入已完成，未出现路由错误。",
  "3 transcripts still need PM review before reply copy is updated.": "还有 3 条对话记录需要 PM 复核后才能更新回复文案。",
  "Keeper channel needed": "需要 Keeper 通道",
  "Project cannot pair Keeper until one channel is designated.": "在指定 Keeper 通道之前，该项目无法与 Keeper 完成配对。",
  "6 executive-security threads remain open without Keeper coverage.": "仍有 6 条高管安全线程未被 Keeper 覆盖。",
  "Escalation wording changed in prompt test batch and awaits PM approval.": "Prompt 测试批次中的升级措辞已变更，等待 PM 批准。",
  "One-time pairing command expired and a new code was issued.": "一次性配对命令已过期，系统已重新发放新代码。",
  "Channel credentials updated and verified for executive desk routing.": "高管工作台路由所需的通道凭据已更新并验证。",
  "Queen completed her scheduled heartbeat with two anomalies logged for follow-up.": "Queen 已完成计划中的心跳检查，并记录了 2 个待跟进异常。",
  "Eight invite codes were generated for the customer-success onboarding wave.": "已为客户成功团队的新一轮入驻生成 8 个邀请码。",
  "A manual Feishu binding override was applied to an existing dashboard account.": "已对现有后台账号应用手动飞书绑定覆盖。",
  "Last heartbeat": "上次心跳",
  "Next scheduled run": "下一次计划运行",
  "Latest anomaly window": "最近异常窗口",
  "Latest trace": "最近 Trace",
  "Input tokens": "输入 Token",
  "Output tokens": "输出 Token",
  "Total tokens": "总 Token",
  "Project setup order": "项目配置顺序",
  "This view mirrors the real handoff order: Feishu settings first, Keeper channel next, Keeper pairing after that, and Scouts as optional extensions.": "这个视图对应真实交付顺序：先配置飞书设置，再确定 Keeper 通道，然后完成 Keeper 配对，最后按需扩展 Scout。",
  "Action needed": "需要处理",
  "Ready to pair": "可开始配对",
  "Blocked by channel setup": "受通道配置阻塞",
  "Project Feishu Settings hold channel_id, feishu_app_id, and Keeper channel designation.": "项目飞书设置中会保存 channel_id、feishu_app_id 以及 Keeper 通道标记。",
  "Exactly one PM-facing channel should be marked is_keeper.": "必须且只能有一个面向 PM 的通道被标记为 is_keeper。",
  "Generate and send the one-time pair command only after the Keeper channel is designated.": "只有在 Keeper 通道确定后，才生成并发送一次性配对命令。",
  "Keeper channel preview": "Keeper 通道预览",
  "Send this exact command": "发送这条精确命令",
  "Pairing is project-specific, uses the Keeper channel, and stays separate from platform invite codes.": "配对命令是项目级的，会使用 Keeper 通道，并与平台邀请码保持隔离。",
  "Copy command": "复制命令",
  "Generate new code": "生成新代码",
  "Agents": "Agents",
  "Negative trend": "负向趋势",
  "Ask Keeper to review a change, create a Scout, or explain a run trace...": "让 Keeper 复核某个变更、创建 Scout，或解释一次运行 Trace...",
  "Start chat": "开始会话",
  "Use sample prompt": "使用示例提示词",
  "Project-level Feishu Channels remain separate from the platform GatewayBot.": "项目级飞书通道与平台 GatewayBot 保持隔离。",
  "Missing": "缺失",
  "Scouts are optional but route-specific.": "Scout 是可选项，但会绑定到具体路由。",
  "Owner": "负责人",
  "Last active": "最近活跃",
  "window": "窗口",
  "scope": "范围",
  "records": "记录数",
  "review_needed": "待复核",
  "Event": "事件",
  "Time": "时间",
  "Scope": "范围",
  "authorized_users": "授权用户",
  "pending_activation": "待激活",
  "active_invites": "活跃邀请码",
  "invite code": "邀请码",
  "activation_mode": "激活方式",
  "in 54 min": "54 分钟后",
  "in 23 hr": "23 小时后",
  "Today": "今天",
  "used": "已使用",
  "expired": "已过期",
  "active": "已启用",
  "pending": "待处理",
  "completed": "已完成",
  "running": "运行中",
  "failed": "失败",
  "error": "异常",
  "idle": "空闲",
  "needs_setup": "待配置",
  "admin": "管理员",
  "member": "成员",
  "bound": "已绑定",
  "not bound": "未绑定",
  "system": "系统",
  "Awaiting Keeper channel and PM pairing": "等待 Keeper 通道与 PM 配对",
  "Customer success pod": "客户成功团队批次",
  "Old test invite": "旧测试邀请码",
  "Mock project added from the prototype create flow.": "该 Mock 项目通过原型中的创建流程加入。",
  "Configure Feishu Settings, then designate a Keeper channel.": "先配置飞书设置，再指定 Keeper 通道。",
  "No keywords configured yet.": "尚未配置关键词。",
  "Feishu settings needed": "需要飞书设置"
};

let currentLocale = "en";

function normalizeLanguage(locale) {
  if (!locale) return "";
  const normalized = String(locale).toLowerCase();
  if (normalized.startsWith("zh")) return "zh";
  if (normalized.startsWith("en")) return "en";
  return LANGUAGE_OPTIONS.some((option) => option.code === normalized) ? normalized : "";
}

function getStoredLanguage() {
  try {
    return normalizeLanguage(window.localStorage.getItem(LANGUAGE_STORAGE_KEY));
  } catch (error) {
    return "";
  }
}

function getBrowserLanguage() {
  try {
    const candidates = [...(window.navigator.languages || []), window.navigator.language, window.navigator.userLanguage];
    for (const candidate of candidates) {
      const normalized = normalizeLanguage(candidate);
      if (normalized) return normalized;
    }
  } catch (error) {
    void error;
  }
  return "en";
}

function setStoredLanguage(locale) {
  currentLocale = normalizeLanguage(locale) || "en";
  try {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, currentLocale);
  } catch (error) {
    void error;
  }
}

function getPageKey() {
  if (document.getElementById("project-view-root")) return "projectDetail";
  if (document.body.classList.contains("redirect-body")) return "index";
  return navPage || "index";
}

function t(key, vars = {}) {
  const messages = I18N[currentLocale] || I18N.en;
  let template = messages[key] || I18N.en[key] || key;
  Object.entries(vars).forEach(([name, value]) => {
    template = template.replaceAll(`{${name}}`, String(value));
  });
  return template;
}

function lt(value) {
  if (currentLocale !== "zh") return value;
  return FREE_TEXT_ZH[value] || value;
}

function ui(enValue, zhValue) {
  return currentLocale === "zh" ? zhValue : enValue;
}

function formatBoolean(value) {
  return value ? t("common.yes") : t("common.no");
}

const projectStatusTones = {
  healthy: { i18nKey: "status.healthy", label: "Healthy", tone: "good" },
  review: { i18nKey: "status.needsReview", label: "Needs review", tone: "warn" },
  scaling: { i18nKey: "status.scaling", label: "Scaling", tone: "neutral" },
};

const projectViewLabels = {
  overview: "project.overview",
  sessions: "project.sessions",
  runs: "project.runs",
  prompts: "project.prompts",
  settings: "project.settings",
  usage: "project.usage",
};

const projects = [
  {
    id: "release-sentinel",
    projectId: "proj_release_sentinel",
    name: "Release Sentinel",
    projectName: "Release Sentinel",
    owner: "PM Li",
    pmUserId: "pm_li",
    createdAt: "2026-03-22",
    status: projectStatusTones.review,
    summary: "Release feedback monitoring for launch channels and PM escalations.",
    channelsCount: 3,
    scoutsCount: 6,
    agentsCount: 3,
    todayNegativeCount: 8,
    pendingFeedbackCount: 2,
    keeperStatus: "active",
    lastActivity: "12 min ago",
    keeperChannelReady: true,
    setupLabel: "Keeper paired",
    pairCommand: "pair KH7D-4Q2N-X81C",
    trend: { labels: ["Apr 04", "Apr 05", "Apr 06", "Apr 07", "Apr 08", "Apr 09", "Apr 10"], values: [5, 7, 6, 9, 11, 10, 8] },
    agents: [
      { name: "Keeper", agentId: "keeper-release", agentType: "keeper", role: "keeper", status: "active", note: "PM-facing coordinator", tone: "good" },
      { name: "Scout A", agentId: "scout-launch-cn", agentType: "scout", role: "scout", status: "active", note: "Launch channel clustering", tone: "neutral" },
      { name: "Scout B", agentId: "scout-launch-intl", agentType: "scout", role: "scout", status: "error", note: "Fallback spike under review", tone: "warn" },
    ],
    scouts: [
      { group: "Launch Alpha", groupName: "Launch Alpha", channel: "Keeper CN", channelId: "ch_keeper_cn", type: "feishu_group", status: "active", skills: "triage, sentiment" },
      { group: "Launch Beta", groupName: "Launch Beta", channel: "Keeper CN", channelId: "ch_keeper_cn", type: "feishu_group", status: "active", skills: "triage, summary" },
      { group: "Bug Watch", groupName: "Bug Watch", channel: "Webhook Intake", channelId: "ch_webhook_ops", type: "webhook", status: "idle", skills: "dedupe, routing" },
    ],
    channels: [
      { label: "Keeper CN", channelId: "ch_keeper_cn", feishuAppId: "cli_8c1b2f", keeper: true, scouts: "Launch Alpha, Launch Beta" },
      { label: "Webhook Intake", channelId: "ch_webhook_ops", feishuAppId: "wh_release_ops", keeper: false, scouts: "Bug Watch" },
      { label: "Backup CN", channelId: "ch_backup_cn", feishuAppId: "cli_3d8f71", keeper: false, scouts: "No scouts" },
    ],
    sessions: [
      { sessionId: "sess_web_01", source: "web", role: "keeper", agentId: "keeper-release", counterparty: "PM Li", startedAt: "Apr 10, 09:12", lastActive: "5 min ago", messages: 14, traceId: "trace-991a" },
      { sessionId: "sess_dm_09", source: "feishu_private", role: "keeper", agentId: "keeper-release", counterparty: "PM Li", startedAt: "Apr 10, 08:25", lastActive: "34 min ago", messages: 9, traceId: "trace-981f" },
      { sessionId: "sess_group_77", source: "feishu_group", role: "scout", agentId: "scout-launch-cn", counterparty: "Launch Alpha", startedAt: "Apr 10, 07:42", lastActive: "1 hr ago", messages: 26, traceId: "trace-97bc" },
    ],
    runs: [
      { runId: "run_991a", status: "completed", role: "keeper", agentId: "keeper-release", source: "web", sender: "PM Li", startedAt: "Apr 10, 09:14", tokens: "18.4k", llmCalls: 3, toolCalls: 2, traceId: "trace-991a" },
      { runId: "run_988d", status: "failed", role: "scout", agentId: "scout-launch-intl", source: "feishu_group", sender: "Launch Beta", startedAt: "Apr 10, 08:53", tokens: "9.2k", llmCalls: 2, toolCalls: 1, traceId: "trace-988d" },
      { runId: "run_live_77", status: "running", role: "scout", agentId: "scout-launch-cn", source: "feishu_group", sender: "Launch Alpha", startedAt: "Apr 10, 08:48", tokens: "5.7k", llmCalls: 1, toolCalls: 1, traceId: "trace-live" },
    ],
    promptTests: [
      { id: "pt-201", testId: "pt-201", title: "Escalation wording v12", shadowPrompt: "shadow_prompt.release_escalation_v12", status: "pending", baseline: "92%", candidate: "89%", note: "Candidate improves clustering but increases fallback tone.", summary: "Compare production and candidate wording for the escalation block." },
      { id: "pt-198", testId: "pt-198", title: "Classifier guardrail fix", shadowPrompt: "shadow_prompt.guardrail_fix", status: "approved", baseline: "88%", candidate: "94%", note: "Approved yesterday after sample-by-sample review.", summary: "Guardrail fix for repeated issue bundles." },
    ],
    changes: [
      { title: "Prompt batch updated", actor: "PM Li", time: "12 min ago", tone: "warn", changeType: "prompt_update", triggeredBy: "pm", agentId: "keeper-release", note: "Escalation wording changed in prompt test batch." },
      { title: "Keeper pairing code regenerated", actor: "System", time: "2 hr ago", tone: "neutral", changeType: "manual", triggeredBy: "system", agentId: "keeper-release", note: "One-time pairing command rotated after reuse window closed." },
      { title: "Webhook channel verified", actor: "Ops Ann", time: "Yesterday", tone: "good", changeType: "config_update", triggeredBy: "system", agentId: "scout-webhook-ops", note: "Incoming route check passed for backup intake." },
    ],
    feedback: [
      { title: "Release complaint cluster", priority: "Priority", tone: "warn", note: "12 unresolved negatives in the last 6 hours." },
      { title: "False positive escalation", priority: "Queued", tone: "neutral", note: "Review transcript from Launch Beta before approving the new prompt." },
    ],
    usage: {
      daily: [
        ["2026-04-10", "gpt-5.4", "148,200", "52,110"],
        ["2026-04-09", "gpt-5.4", "132,400", "48,720"],
        ["2026-04-08", "gpt-5.4-mini", "94,310", "31,005"],
      ],
      agents: [
        ["keeper-release", "gpt-5.4", "182", "$412", "200,310"],
        ["scout-launch-cn", "gpt-5.4-mini", "241", "$188", "125,315"],
        ["scout-launch-intl", "gpt-5.4-mini", "117", "$102", "78,940"],
      ],
      sessions: [
        ["sess-web-01", "gpt-5.4", "12", "$28", "22,410", "8,205"],
        ["sess-feishu-09", "gpt-5.4", "9", "$21", "18,202", "7,900"],
        ["sess-group-77", "gpt-5.4-mini", "18", "$14", "14,110", "4,620"],
      ],
    },
  },
  {
    id: "nps-watch",
    projectId: "proj_nps_watch",
    name: "NPS Watch",
    projectName: "NPS Watch",
    owner: "CS Team",
    pmUserId: "cs_lead",
    createdAt: "2026-03-10",
    status: projectStatusTones.healthy,
    summary: "Customer-success promoter and detractor tracking with weekly transcript review.",
    channelsCount: 2,
    scoutsCount: 4,
    agentsCount: 2,
    todayNegativeCount: 3,
    pendingFeedbackCount: 1,
    keeperStatus: "active",
    lastActivity: "29 min ago",
    keeperChannelReady: true,
    setupLabel: "Ready",
    pairCommand: "pair NY2A-8H1M-Q44R",
    trend: { labels: ["Apr 04", "Apr 05", "Apr 06", "Apr 07", "Apr 08", "Apr 09", "Apr 10"], values: [4, 5, 4, 6, 5, 4, 3] },
    agents: [
      { name: "Keeper", agentId: "keeper-nps", agentType: "keeper", role: "keeper", status: "active", note: "CS-facing reviewer", tone: "good" },
      { name: "Scout NPS", agentId: "scout-nps-detractors", agentType: "scout", role: "scout", status: "active", note: "Detractor clustering", tone: "neutral" },
    ],
    scouts: [
      { group: "Promoters", groupName: "Promoters", channel: "CS Keeper", channelId: "ch_cs_keeper", type: "feishu_group", status: "active", skills: "summary, handoff" },
      { group: "Detractors", groupName: "Detractors", channel: "CS Keeper", channelId: "ch_cs_keeper", type: "feishu_group", status: "active", skills: "triage, escalation" },
    ],
    channels: [
      { label: "CS Keeper", channelId: "ch_cs_keeper", feishuAppId: "cli_cs_221", keeper: true, scouts: "Promoters, Detractors" },
      { label: "Survey Import", channelId: "ch_survey_ingest", feishuAppId: "cli_survey_901", keeper: false, scouts: "No scouts" },
    ],
    sessions: [
      { sessionId: "sess_cs_web_01", source: "web", role: "keeper", agentId: "keeper-nps", counterparty: "CS lead", startedAt: "Apr 10, 09:01", lastActive: "21 min ago", messages: 8, traceId: "trace-nps-01" },
      { sessionId: "sess_cs_group_12", source: "feishu_group", role: "scout", agentId: "scout-nps-detractors", counterparty: "Detractors", startedAt: "Apr 10, 08:12", lastActive: "44 min ago", messages: 17, traceId: "trace-nps-12" },
    ],
    runs: [
      { runId: "run_nps_01", status: "completed", role: "keeper", agentId: "keeper-nps", source: "web", sender: "CS lead", startedAt: "Apr 10, 09:02", tokens: "7.3k", llmCalls: 2, toolCalls: 1, traceId: "trace-nps-01" },
      { runId: "run_nps_12", status: "completed", role: "scout", agentId: "scout-nps-detractors", source: "feishu_group", sender: "Detractors", startedAt: "Apr 10, 08:13", tokens: "11.8k", llmCalls: 2, toolCalls: 2, traceId: "trace-nps-12" },
    ],
    promptTests: [
      { id: "pt-301", testId: "pt-301", title: "Response empathy update", shadowPrompt: "shadow_prompt.nps_empathy_update", status: "pending", baseline: "86%", candidate: "91%", note: "Candidate reduces abrupt wording in detractor escalations.", summary: "Review the updated empathy framing for CS follow-up." },
    ],
    changes: [
      { title: "Survey import channel verified", actor: "CS Team", time: "29 min ago", tone: "good", changeType: "config_update", triggeredBy: "system", agentId: "keeper-nps", note: "Daily survey import completed without routing errors." },
    ],
    feedback: [
      { title: "Detractor callbacks pending", priority: "Queued", tone: "neutral", note: "3 transcripts still need PM review before reply copy is updated." },
    ],
    usage: {
      daily: [
        ["2026-04-10", "gpt-5.4-mini", "88,200", "24,410"],
        ["2026-04-09", "gpt-5.4-mini", "81,900", "22,770"],
      ],
      agents: [
        ["keeper-nps", "gpt-5.4-mini", "96", "$72", "74,220"],
        ["scout-nps-detractors", "gpt-5.4-mini", "131", "$91", "96,390"],
      ],
      sessions: [
        ["sess_cs_web_01", "gpt-5.4-mini", "8", "$6", "5,220", "1,810"],
        ["sess_cs_group_12", "gpt-5.4-mini", "17", "$11", "8,110", "3,220"],
      ],
    },
  },
  {
    id: "vip-desk",
    projectId: "proj_vip_desk",
    name: "VIP Desk",
    projectName: "VIP Desk",
    owner: "Ops Ann",
    pmUserId: "ops_ann",
    createdAt: "2026-04-01",
    status: projectStatusTones.scaling,
    summary: "Executive support flows with tighter review, routing, and security oversight.",
    channelsCount: 4,
    scoutsCount: 8,
    agentsCount: 4,
    todayNegativeCount: 9,
    pendingFeedbackCount: 1,
    keeperStatus: "needs_setup",
    lastActivity: "7 min ago",
    keeperChannelReady: false,
    setupLabel: "Keeper channel needed",
    pairCommand: "pair VP9D-3R7X-L52A",
    trend: { labels: ["Apr 04", "Apr 05", "Apr 06", "Apr 07", "Apr 08", "Apr 09", "Apr 10"], values: [2, 3, 5, 5, 7, 8, 9] },
    agents: [
      { name: "Keeper", agentId: "keeper-vip", agentType: "keeper", role: "keeper", status: "pending", note: "Waiting on Keeper channel", tone: "warn" },
      { name: "Scout Exec", agentId: "scout-vip-exec", agentType: "scout", role: "scout", status: "active", note: "Executive issue intake", tone: "neutral" },
      { name: "Scout Sec", agentId: "scout-vip-sec", agentType: "scout", role: "scout", status: "active", note: "Security follow-up", tone: "neutral" },
    ],
    scouts: [
      { group: "Exec Requests", groupName: "Exec Requests", channel: "Executive Intake", channelId: "ch_exec_intake", type: "feishu_group", status: "active", skills: "routing, urgency" },
      { group: "Security Follow-up", groupName: "Security Follow-up", channel: "Security Desk", channelId: "ch_security_desk", type: "feishu_group", status: "active", skills: "policy, escalation" },
    ],
    channels: [
      { label: "Executive Intake", channelId: "ch_exec_intake", feishuAppId: "cli_exec_445", keeper: false, scouts: "Exec Requests" },
      { label: "Security Desk", channelId: "ch_security_desk", feishuAppId: "cli_sec_551", keeper: false, scouts: "Security Follow-up" },
      { label: "VIP Backup", channelId: "ch_vip_backup", feishuAppId: "cli_vip_backup", keeper: false, scouts: "No scouts" },
      { label: "Pending Keeper", channelId: "ch_pending_keeper", feishuAppId: "cli_pending_keeper", keeper: false, scouts: "No scouts" },
    ],
    sessions: [
      { sessionId: "sess_vip_group_02", source: "feishu_group", role: "scout", agentId: "scout-vip-exec", counterparty: "Exec Requests", startedAt: "Apr 10, 09:21", lastActive: "7 min ago", messages: 12, traceId: "trace-vip-02" },
    ],
    runs: [
      { runId: "run_vip_02", status: "running", role: "scout", agentId: "scout-vip-exec", source: "feishu_group", sender: "Exec Requests", startedAt: "Apr 10, 09:21", tokens: "6.1k", llmCalls: 1, toolCalls: 1, traceId: "trace-vip-02" },
    ],
    promptTests: [
      { id: "pt-401", testId: "pt-401", title: "VIP escalation strictness", shadowPrompt: "shadow_prompt.vip_escalation_strict", status: "pending", baseline: "90%", candidate: "90%", note: "Blocked on Keeper channel setup before rollout.", summary: "Compare stricter routing rules for executive escalations." },
    ],
    changes: [
      { title: "Keeper channel still unset", actor: "Ops Ann", time: "7 min ago", tone: "warn", changeType: "config_update", triggeredBy: "pm", agentId: "keeper-vip", note: "Project cannot pair Keeper until one channel is designated." },
    ],
    feedback: [
      { title: "Security queue growing", priority: "Priority", tone: "warn", note: "6 executive-security threads remain open without Keeper coverage." },
    ],
    usage: {
      daily: [
        ["2026-04-10", "gpt-5.4", "162,500", "44,100"],
        ["2026-04-09", "gpt-5.4", "151,220", "39,810"],
      ],
      agents: [
        ["scout-vip-exec", "gpt-5.4", "118", "$214", "142,800"],
        ["scout-vip-sec", "gpt-5.4", "74", "$138", "96,420"],
      ],
      sessions: [
        ["sess_vip_group_02", "gpt-5.4", "12", "$18", "9,300", "3,180"],
      ],
    },
  },
];

const accountUsage = {
  days: 14,
  metrics: [
    { label: "Input tokens", value: "1,482,300" },
    { label: "Output tokens", value: "504,910" },
    { label: "Total tokens", value: "1,987,210" },
  ],
  dailyRows: [
    ["2026-04-10", "gpt-5.4", "402,100", "112,900"],
    ["2026-04-09", "gpt-5.4", "381,230", "108,440"],
    ["2026-04-08", "gpt-5.4-mini", "289,110", "96,005"],
    ["2026-04-07", "gpt-5.4-mini", "276,000", "87,220"],
  ],
  projectRows: [
    ["proj_release_sentinel", "gpt-5.4", "482", "$912", "820,000"],
    ["proj_vip_desk", "gpt-5.4", "219", "$508", "610,000"],
    ["proj_nps_watch", "gpt-5.4-mini", "301", "$238", "390,000"],
  ],
  trend: { labels: ["Mar 30", "Apr 01", "Apr 03", "Apr 05", "Apr 07", "Apr 09", "Apr 10"], values: [1.1, 1.4, 1.6, 1.7, 1.9, 1.8, 2.0] },
};

const auditData = {
  project: [
    { scope: "Release Sentinel", event: "Prompt batch updated", actor: "PM Li", time: "12 min ago", changeType: "prompt_update", triggeredBy: "pm", agentId: "keeper-release", tone: "warn", detail: "Escalation wording changed in prompt test batch and awaits PM approval." },
    { scope: "Release Sentinel", event: "Keeper code rotated", actor: "System", time: "2 hr ago", changeType: "manual", triggeredBy: "system", agentId: "keeper-release", tone: "neutral", detail: "One-time pairing command expired and a new code was issued." },
    { scope: "VIP Desk", event: "Feishu app changed", actor: "Ops Ann", time: "Yesterday", changeType: "config_update", triggeredBy: "pm", agentId: "scout-vip-exec", tone: "good", detail: "Channel credentials updated and verified for executive desk routing." },
  ],
  platform: [
    { scope: "Queen", event: "Hourly heartbeat completed", actor: "queen:__platform__", time: "6 min ago", changeType: "manual", triggeredBy: "system", agentId: "queen:__platform__", tone: "good", detail: "Queen completed her scheduled heartbeat with two anomalies logged for follow-up." },
    { scope: "Admin", event: "Invite batch created", actor: "Admin TW", time: "1 hr ago", changeType: "manual", triggeredBy: "system", agentId: "queen:__platform__", tone: "neutral", detail: "Eight invite codes were generated for the customer-success onboarding wave." },
    { scope: "Gateway", event: "Existing-account binding changed", actor: "Admin TW", time: "Today", changeType: "config_update", triggeredBy: "system", agentId: "queen:__platform__", tone: "warn", detail: "A manual Feishu binding override was applied to an existing dashboard account." },
  ],
};

const adminData = {
  queen: {
    status: "healthy",
    heartbeat: "6 min ago",
    nextRun: "in 54 min",
    anomalies: 2,
    latestTrace: "trace-queen-001",
    cards: [
      { label: "Last heartbeat", value: "2026-04-10 09:07" },
      { label: "Next scheduled run", value: "2026-04-10 10:07" },
      { label: "Latest anomaly window", value: "2 events" },
      { label: "Latest trace", value: "trace-queen-001" },
    ],
  },
  runs: [
    ["2026-04-10 09:07", "completed", "9.1 s", "1", "3", "trace-queen-001"],
    ["2026-04-10 08:07", "completed", "8.4 s", "1", "2", "trace-queen-000"],
    ["2026-04-10 07:07", "completed", "8.8 s", "1", "2", "trace-queen-ff9"],
  ],
  users: [
    { username: "terry", role: "admin", status: "active", feishuBinding: "bound", feishuId: "ou_admin_001", invitedBy: "system" },
    { username: "pm_li", role: "member", status: "pending_activation", feishuBinding: "not bound", feishuId: "-", invitedBy: "terry" },
    { username: "ops_ann", role: "member", status: "active", feishuBinding: "bound", feishuId: "ou_ops_223", invitedBy: "terry" },
  ],
  inviteCodes: [
    { code: "INV-ALPHA1", status: "active", expires: "in 23 hr", note: "Customer success pod", activationMode: "pending_activation" },
    { code: "INV-BETA2", status: "used", expires: "used", note: "PM Li onboarding", activationMode: "active" },
    { code: "INV-GAMMA3", status: "expired", expires: "expired", note: "Old test invite", activationMode: "pending_activation" },
  ],
};

const settingsData = {
  username: "terry",
  role: "admin",
  note: "Password changes are account-level only in the current dashboard.",
};

const projectTemplateSeeds = {
  custom: {
    name: "",
    keywords: "",
    summary: "Custom workspace for Keeper, Scouts, audit history, and runtime monitoring.",
  },
  release: {
    name: "Release Readiness Monitor",
    keywords: "launch issue, regression, escalation",
    summary: "Launch monitoring with Keeper pairing, Scout routing, and release escalation review.",
  },
  support: {
    name: "Customer Success Watch",
    keywords: "detractor, promoter, callback",
    summary: "Customer success workspace for detractor review, transcript triage, and PM follow-up.",
  },
  vip: {
    name: "Executive Escalation Desk",
    keywords: "vip issue, executive request, security follow-up",
    summary: "Executive operations workspace for high-priority routing and controlled PM escalation.",
  },
};

function getProject(projectId) {
  return projects.find((project) => project.id === projectId) || projects[0];
}

function setActiveNav() {
  document.querySelectorAll("[data-nav]").forEach((link) => {
    link.classList.toggle("is-active", link.dataset.nav === navPage);
  });
}

function initSidebarToggle() {
  const toggle = document.getElementById("sidebar-toggle");
  if (!toggle) return;

  const applyCollapsedState = (collapsed) => {
    document.documentElement.classList.toggle("sidebar-collapsed", collapsed);
    document.body.classList.toggle("sidebar-collapsed", collapsed);
    toggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
    toggle.setAttribute("aria-label", collapsed ? t("sidebar.expand") : t("sidebar.collapse"));
  };

  applyCollapsedState(window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true");

  toggle.addEventListener("click", () => {
    const nextCollapsed = !document.body.classList.contains("sidebar-collapsed");
    applyCollapsedState(nextCollapsed);
    window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(nextCollapsed));
  });
}

function badgeMarkup(item) {
  const label = item.i18nKey ? t(item.i18nKey) : lt(item.label);
  return `<span class="status-badge ${item.tone}"><span class="dot"></span>${label}</span>`;
}

function badgeFromTone(label, tone) {
  return badgeMarkup({ label: lt(label), tone });
}

function toneForRunStatus(status) {
  if (status === "completed" || status === "active") return "good";
  if (status === "failed" || status === "error" || status === "pending") return "warn";
  return "neutral";
}

function userStatusLabel(status) {
  return status === "pending_activation" ? ui("pending activation", "待激活") : lt(status);
}

function toneForUserStatus(status) {
  return status === "active" ? "good" : status === "pending_activation" ? "warn" : "neutral";
}

function parseMetricNumber(value) {
  return Number(String(value).replace(/[^0-9.]/g, ""));
}

function formatWholeNumber(value) {
  return Math.round(value).toLocaleString(currentLocale === "zh" ? "zh-CN" : "en-US");
}

function renderLineChart(targetId, trend, ySuffix = "") {
  const target = document.getElementById(targetId);
  if (!target || !trend || !trend.values || trend.values.length === 0) return;

  const width = 680;
  const height = 220;
  const padding = { top: 14, right: 16, bottom: 22, left: 10 };
  const innerWidth = width - padding.left - padding.right;
  const innerHeight = height - padding.top - padding.bottom;
  const max = Math.max(...trend.values) * 1.08;
  const min = Math.min(...trend.values) * 0.86;
  const xStep = innerWidth / Math.max(trend.values.length - 1, 1);

  const yFor = (value) => {
    if (max === min) return padding.top + innerHeight / 2;
    return padding.top + ((max - value) / (max - min)) * innerHeight;
  };

  const points = trend.values.map((value, index) => ({
    x: padding.left + index * xStep,
    y: yFor(value),
    value,
    label: trend.labels[index],
  }));

  const linePath = points.map((point, index) => `${index === 0 ? "M" : "L"}${point.x} ${point.y}`).join(" ");
  const areaPath = `${linePath} L ${points[points.length - 1].x} ${height - padding.bottom} L ${points[0].x} ${height - padding.bottom} Z`;

  const gridLines = [0.2, 0.45, 0.7].map((ratio) => {
    const y = padding.top + innerHeight * ratio;
    return `<line class="chart-grid-line" x1="${padding.left}" y1="${y}" x2="${width - padding.right}" y2="${y}"></line>`;
  }).join("");

  const dots = points.map((point) => (
    `<circle class="chart-dot" cx="${point.x}" cy="${point.y}" r="4.5"><title>${point.label}: ${point.value}${ySuffix}</title></circle>`
  )).join("");

  target.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Trend chart">
      <defs>
        <linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(15, 107, 75, 0.20)"></stop>
          <stop offset="100%" stop-color="rgba(15, 107, 75, 0.02)"></stop>
        </linearGradient>
      </defs>
      ${gridLines}
      <path class="chart-area" d="${areaPath}"></path>
      <path class="chart-line" d="${linePath}"></path>
      ${dots}
    </svg>
    <div class="chart-axis-row">
      <span>${trend.labels[0]}</span>
      <span>${trend.labels[trend.labels.length - 1]}</span>
    </div>
  `;
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getRecentProjectId() {
  try {
    return window.localStorage.getItem(RECENT_PROJECT_STORAGE_KEY) || "";
  } catch (error) {
    return "";
  }
}

function setRecentProjectId(projectId) {
  try {
    window.localStorage.setItem(RECENT_PROJECT_STORAGE_KEY, projectId);
  } catch (error) {
    void error;
  }
}

function setTextContent(selector, value) {
  const element = document.querySelector(selector);
  if (element) element.textContent = value;
}

function setAllTextContent(selector, values) {
  document.querySelectorAll(selector).forEach((element, index) => {
    if (values[index] != null) element.textContent = values[index];
  });
}

function getLanguageLabel(locale) {
  return t(locale === "zh" ? "lang.zhLabel" : "lang.enLabel");
}

function closeLanguageMenu() {
  const switcher = document.querySelector(".language-switch");
  if (!switcher) return;
  switcher.classList.remove("is-open");
  const trigger = switcher.querySelector(".language-trigger");
  const menu = switcher.querySelector(".language-menu");
  if (trigger) trigger.setAttribute("aria-expanded", "false");
  if (menu) menu.hidden = true;
}

function initLanguageSwitcher() {
  const appnav = document.querySelector(".platform-appnav");
  if (!appnav || appnav.querySelector(".language-switch")) return;
  const avatar = appnav.querySelector(".avatar-chip");
  const switcher = document.createElement("div");
  switcher.className = "language-switch";
  const optionsMarkup = LANGUAGE_OPTIONS.map((option) => `
    <button class="language-option" type="button" data-language="${option.code}" role="menuitemradio">
      <span class="language-option-label">${getLanguageLabel(option.code)}</span>
      <span class="language-option-short">${option.shortLabel}</span>
    </button>
  `).join("");
  switcher.innerHTML = `
    <button class="language-trigger" type="button" aria-haspopup="menu" aria-expanded="false" aria-label="${t("lang.menuAria")}">
      <span class="language-trigger-icon" aria-hidden="true">
        <svg viewBox="0 0 20 20" focusable="false">
          <circle cx="10" cy="10" r="6.5"></circle>
          <path d="M3.5 10h13"></path>
          <path d="M10 3.5a10.8 10.8 0 0 1 0 13"></path>
          <path d="M10 3.5a10.8 10.8 0 0 0 0 13"></path>
        </svg>
      </span>
      <span class="language-trigger-copy">
        <span class="language-trigger-label">${t("lang.selector")}</span>
        <strong class="language-trigger-value">${getLanguageLabel(currentLocale)}</strong>
      </span>
      <span class="language-trigger-caret" aria-hidden="true"></span>
    </button>
    <div class="language-menu" role="menu" aria-label="${t("lang.menuAria")}" hidden>
      ${optionsMarkup}
    </div>
  `;
  appnav.insertBefore(switcher, avatar || null);

  switcher.addEventListener("click", (event) => {
    const trigger = event.target.closest(".language-trigger");
    if (trigger) {
      const isOpen = switcher.classList.toggle("is-open");
      trigger.setAttribute("aria-expanded", isOpen ? "true" : "false");
      const menu = switcher.querySelector(".language-menu");
      if (menu) menu.hidden = !isOpen;
      return;
    }

    const button = event.target.closest("[data-language]");
    if (!button) return;
    setStoredLanguage(button.dataset.language);
    closeLanguageMenu();
    applyLanguage();
  });

  document.addEventListener("click", (event) => {
    if (!switcher.contains(event.target)) closeLanguageMenu();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeLanguageMenu();
  });
}

function updateLanguageSwitcher() {
  const switcher = document.querySelector(".language-switch");
  if (!switcher) return;
  const label = switcher.querySelector(".language-trigger-label");
  const value = switcher.querySelector(".language-trigger-value");
  const trigger = switcher.querySelector(".language-trigger");
  const menu = switcher.querySelector(".language-menu");

  if (label) label.textContent = t("lang.selector");
  if (value) value.textContent = getLanguageLabel(currentLocale);
  if (trigger) trigger.setAttribute("aria-label", t("lang.menuAria"));
  if (menu) menu.setAttribute("aria-label", t("lang.menuAria"));

  switcher.querySelectorAll("[data-language]").forEach((button) => {
    const isActive = button.dataset.language === currentLocale;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-checked", isActive ? "true" : "false");
    const labelNode = button.querySelector(".language-option-label");
    if (labelNode) labelNode.textContent = getLanguageLabel(button.dataset.language);
  });
}

function applyDomTextTranslations() {
  if (currentLocale !== "zh") return;

  const replacements = Object.entries(FREE_TEXT_ZH).sort((a, b) => b[0].length - a[0].length);
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node = walker.nextNode();
  while (node) {
    if (node.parentElement && !["SCRIPT", "STYLE"].includes(node.parentElement.tagName)) {
      let nextValue = node.nodeValue;
      replacements.forEach(([source, target]) => {
        if (nextValue.includes(source)) nextValue = nextValue.replaceAll(source, target);
      });
      node.nodeValue = nextValue;
    }
    node = walker.nextNode();
  }

  document.querySelectorAll("[data-tooltip]").forEach((element) => {
    const text = element.getAttribute("data-tooltip");
    if (!text) return;
    element.setAttribute("data-tooltip", lt(text));
  });
}

function applyStaticTranslations() {
  document.documentElement.lang = currentLocale === "zh" ? "zh-CN" : "en";
  if (document.body) document.body.dataset.locale = currentLocale;

  const pageKey = getPageKey();
  const titles = {
    index: currentLocale === "zh" ? "OpenHive 平台概念 v2.1" : "OpenHive Platform Concept v2.1",
    projects: currentLocale === "zh" ? "OpenHive 平台概念 v2.1 - 项目" : "OpenHive Platform Concept v2.1 - Projects",
    projectDetail: currentLocale === "zh" ? "OpenHive 平台概念 v2.1 - 项目工作区" : "OpenHive Platform Concept v2.1 - Project Workspace",
    usage: currentLocale === "zh" ? "OpenHive 平台概念 v2.1 - 用量" : "OpenHive Platform Concept v2.1 - Usage",
    audit: currentLocale === "zh" ? "OpenHive 平台概念 v2.1 - 审计" : "OpenHive Platform Concept v2.1 - Audit",
    settings: currentLocale === "zh" ? "OpenHive 平台概念 v2.1 - 设置" : "OpenHive Platform Concept v2.1 - Settings",
    admin: currentLocale === "zh" ? "OpenHive 平台概念 v2.1 - 管理后台" : "OpenHive Platform Concept v2.1 - Admin",
  };
  if (titles[pageKey]) document.title = titles[pageKey];

  setAllTextContent(".nav-section-label", [t("sidebar.operate"), t("sidebar.manage")]);
  setTextContent('[data-nav="projects"] .nav-link-main span:last-child', t("sidebar.projects"));
  setTextContent('[data-nav="usage"] .nav-link-main span:last-child', t("sidebar.usage"));
  setTextContent('[data-nav="audit"] .nav-link-main span:last-child', t("sidebar.audit"));
  setTextContent('[data-nav="settings"] .nav-link-main span:last-child', t("sidebar.settings"));
  setTextContent('[data-nav="admin"] .nav-link-main span:last-child', t("sidebar.admin"));
  setTextContent(".sidebar-note strong", t("sidebar.noteTitle"));
  setTextContent(".sidebar-note p", t("sidebar.noteBody"));
  setAllTextContent(".workspace-switchers .workspace-chip", [t("workspace.personal"), t("workspace.platform")]);
  setAllTextContent(".platform-appnav-link", [t("appnav.dashboard"), t("appnav.docs")]);

  if (pageKey === "projects") {
    setAllTextContent(".topbar-breadcrumbs span", [t("workspace.platform"), "/", t("page.projects.title")]);
    setTextContent(".page-header .kicker", t("page.projects.title"));
    setTextContent(".page-header .page-title", t("page.projects.title"));
    setTextContent(".page-header .page-subtitle", t("page.projects.subtitle"));
    setAllTextContent(".page-actions .ghost-button", [t("page.projects.templates")]);
    setAllTextContent(".page-actions .primary-button", [t("page.projects.newProject")]);
    setTextContent(".platform-status-banner .kicker", t("page.projects.platformStatus"));
    setTextContent(".platform-status-banner .surface-title", t("page.projects.platformHealthy"));
    setTextContent(".platform-status-banner .surface-copy", t("page.projects.platformCopy"));
    const platformBadge = document.querySelector(".platform-status-banner .status-badge");
    if (platformBadge) platformBadge.innerHTML = `<span class="dot"></span>${t("common.healthy")}`;
    setTextContent("#project-create-modal .kicker", t("page.projects.newProject"));
    setTextContent("#project-create-title", t("page.projects.modalTitle"));
    setTextContent("#project-create-modal .surface-copy", t("page.projects.modalCopy"));
    setAllTextContent("#project-create-form .mini-label", [t("page.projects.template"), "project_name", t("page.projects.keywords")]);
    setTextContent('#project-template option[value="custom"]', t("page.projects.templateCustom"));
    setTextContent('#project-template option[value="release"]', t("page.projects.templateRelease"));
    setTextContent('#project-template option[value="support"]', t("page.projects.templateSupport"));
    setTextContent('#project-template option[value="vip"]', t("page.projects.templateVip"));
    const nameInput = document.getElementById("project-name-input");
    const keywordsInput = document.getElementById("project-keywords-input");
    if (nameInput) nameInput.placeholder = t("page.projects.modalPlaceholderName");
    if (keywordsInput) keywordsInput.placeholder = t("page.projects.modalPlaceholderKeywords");
    setAllTextContent(".modal-actions .ghost-button", [t("common.cancel")]);
    setAllTextContent('.modal-actions .primary-button[type="submit"]', [t("common.createProject")]);
  } else if (pageKey === "projectDetail") {
    const crumbLink = document.querySelector(".topbar-breadcrumbs a");
    if (crumbLink) crumbLink.textContent = t("common.projects");
    const openAudit = document.querySelector(".topbar-right .ghost-button");
    if (openAudit) openAudit.textContent = t("page.projectDetail.openAudit");
    setTextContent(".page-header .kicker", t("page.projectDetail.title"));
    setTextContent(".page-header .page-subtitle", t("page.projectDetail.subtitle"));
    setAllTextContent(".page-actions .ghost-button", [t("page.projectDetail.pairKeeper")]);
    setAllTextContent(".page-actions .primary-button", [t("page.projectDetail.promptReview")]);
    document.querySelectorAll("[data-project-view]").forEach((button) => {
      button.textContent = t(projectViewLabels[button.dataset.projectView]);
    });
  } else if (pageKey === "usage") {
    setAllTextContent(".topbar-breadcrumbs span", [t("workspace.platform"), "/", t("page.usage.title")]);
    setTextContent(".page-header .kicker", t("page.usage.title"));
    setTextContent(".page-header .page-title", t("page.usage.title"));
    setTextContent(".page-header .page-subtitle", t("page.usage.subtitle"));
    setTextContent(".usage-overview-shell .kicker", t("page.usage.overview"));
    setTextContent(".usage-overview-shell .surface-title", t("page.usage.accountScope"));
    setTextContent(".usage-overview-shell .surface-copy", t("page.usage.accountCopy"));
    setTextContent(".usage-overview-shell .ghost-button", t("common.exportCsv"));
  } else if (pageKey === "audit") {
    setAllTextContent(".topbar-breadcrumbs span", [t("workspace.platform"), "/", t("page.audit.title").replace(" Log", "")]);
    setTextContent(".page-header .kicker", t("common.audit"));
    setTextContent(".page-header .page-title", t("page.audit.title"));
    setTextContent(".page-header .page-subtitle", t("page.audit.subtitle"));
    setAllTextContent(".audit-scope-toggle .ghost-button", [t("page.audit.projectScope"), t("page.audit.platformScope")]);
    setTextContent(".audit-review-shell .kicker", t("page.audit.review"));
    setTextContent(".audit-review-shell .surface-title", t("page.audit.changeRecords"));
    setTextContent(".audit-review-shell .surface-copy", t("page.audit.reviewCopy"));
    setTextContent(".audit-toolbar .results-meta", t("page.audit.newestFirst"));
    setTextContent(".audit-records-surface .surface-title", t("page.audit.records"));
    setTextContent(".audit-records-surface .surface-copy", t("page.audit.recordsCopy"));
  } else if (pageKey === "settings") {
    setAllTextContent(".topbar-breadcrumbs span", [t("workspace.platform"), "/", t("page.settings.title")]);
    setTextContent(".page-header .kicker", t("page.settings.title"));
    setTextContent(".page-header .page-title", t("page.settings.title"));
    setTextContent(".page-header .page-subtitle", t("page.settings.subtitle"));
    setTextContent("#settings-account-surface .kicker", t("page.settings.account"));
    const title = document.querySelector("#settings-account-surface .surface-title");
    if (title) title.childNodes[0].textContent = `${t("page.settings.signedInAs")} `;
    setTextContent("#settings-account-surface .surface-copy", t("page.settings.passwordCopy"));
    setAllTextContent("#settings-password-form .mini-label", [t("page.settings.currentPassword"), t("page.settings.newPassword"), t("page.settings.confirmPassword")]);
    setTextContent('#settings-password-form .primary-button', t("page.settings.changePassword"));
    setTextContent("#settings-language-surface .kicker", t("page.settings.preferences"));
    setTextContent("#settings-language-surface .surface-title", t("page.settings.language"));
    setTextContent("#settings-language-surface .surface-copy", t("page.settings.languageCopy"));
    setTextContent("#settings-language-surface .mini-label", t("page.settings.languageField"));
    setTextContent("#settings-language-hint", t("page.settings.languageHint"));
    setTextContent("#settings-notes-surface .kicker", t("page.settings.notes"));
    setTextContent("#settings-notes-surface .surface-title", t("page.settings.currentScope"));
    const noteTitles = document.querySelectorAll("#settings-notes-surface .list-title");
    if (noteTitles[0]) noteTitles[0].textContent = t("page.settings.noWorkspaceControls");
    if (noteTitles[1]) noteTitles[1].textContent = t("page.settings.cookieSession");
    const noteCopies = document.querySelectorAll("#settings-notes-surface .queue-copy");
    if (noteCopies[0]) noteCopies[0].textContent = t("page.settings.noWorkspaceControlsCopy");
    if (noteCopies[1]) noteCopies[1].textContent = t("page.settings.cookieSessionCopy");
  } else if (pageKey === "admin") {
    setAllTextContent(".topbar-breadcrumbs span", [t("workspace.platform"), "/", t("page.admin.title")]);
    setTextContent(".topbar-right .ghost-button", t("page.admin.openPlatformAudit"));
    setTextContent(".page-header .kicker", t("common.admin"));
    setTextContent(".page-header .page-title", t("page.admin.title"));
    setTextContent(".page-header .page-subtitle", t("page.admin.subtitle"));
    setAllTextContent(".page-actions .ghost-button", [t("page.admin.platformAudit")]);
    setAllTextContent(".page-actions .primary-button", [t("common.refresh")]);
    setTextContent(".admin-overview-shell .kicker", t("page.admin.overview"));
    setTextContent(".admin-overview-shell .surface-title", t("page.admin.platformControls"));
    setTextContent(".admin-overview-shell .surface-copy", t("page.admin.overviewCopy"));
    setTextContent(".admin-hero-card .kicker", t("page.admin.platformMonitor"));
    setTextContent(".admin-hero-card .surface-title", t("page.admin.queenMonitor"));
    setTextContent(".admin-hero-card .surface-copy", t("page.admin.queenCopy"));
    const heroBadge = document.querySelector(".admin-hero-card .status-badge");
    if (heroBadge) heroBadge.innerHTML = `<span class="dot"></span>${t("common.healthy")}`;
  }
}

function applyLanguage() {
  currentLocale = getStoredLanguage() || currentLocale || getBrowserLanguage();
  applyStaticTranslations();
  renderProjectsHome();
  renderProjectWorkspace();
  renderUsageOverview();
  renderAuditPage();
  initSettingsForm();
  renderAdminPage();
  applyDomTextTranslations();
}

function renderTableCellContent(cell) {
  const text = cell == null ? "" : String(cell);
  if (/<[a-z][\s\S]*>/i.test(text)) return text;
  return `<span class="table-text-clamp" data-tooltip="${escapeHtml(text)}">${escapeHtml(text)}</span>`;
}

function tableMarkup(columns, rows, options = {}) {
  const rowClass = options.rowClass || "prototype-table";
  return `
    <div class="table prototype-table-wrapper">
      <div class="table-header-row ${rowClass}">
        ${columns.map((column) => `<div class="table-header">${column}</div>`).join("")}
      </div>
      ${rows.map((row) => `
        <div class="table-row ${rowClass}">
          ${row.map((cell, index) => `<div class="table-cell" data-label="${columns[index]}">${renderTableCellContent(cell)}</div>`).join("")}
        </div>
      `).join("")}
    </div>
  `;
}

function workspaceViewHeader(config) {
  const actions = config.actions || [];
  return `
    <section class="workspace-view-hero">
      <div class="workspace-view-copy">
        <span class="kicker">${config.kicker}</span>
        <strong class="surface-title">${config.title}</strong>
        <p class="surface-copy">${config.copy}</p>
      </div>
      ${actions.length > 0 ? `
        <div class="workspace-view-actions">
          ${actions.map((action) => action.href
            ? `<a class="ghost-button" href="${action.href}">${action.label}</a>`
            : `<button class="${action.primary ? "primary-button" : "ghost-button"}" type="button"${action.target ? ` data-project-jump="${action.target}"` : ""}${action.modal ? " data-open-project-modal" : ""}>${action.label}</button>`
          ).join("")}
        </div>
      ` : ""}
    </section>
  `;
}

function renderProjectsHome() {
  const cards = document.getElementById("projects-home-grid");
  const setup = document.getElementById("projects-setup-guide");
  if (!cards || !setup) return;
  const activeAgents = projects.flatMap((project) => project.agents || []).filter((agent) => agent.status === "active").length;
  const readyProjects = projects.filter((project) => project.keeperChannelReady).length;
  const totalNegatives = projects.reduce((sum, project) => sum + (project.todayNegativeCount || 0), 0);
  const currentProjectId = getRecentProjectId() || projects[0]?.id || "";
  const navCount = document.querySelector('[data-nav="projects"] .nav-link-count');
  if (navCount) navCount.textContent = String(projects.length);

  cards.innerHTML = `
    <section class="surface surface-compact">
      ${workspaceViewHeader({
        kicker: t("page.projects.title"),
        title: t("projects.allProjects"),
        copy: t("projects.copy"),
        actions: [
          { label: ui(`${projects.length} projects`, `${projects.length} 个项目`) },
          { label: t("page.projects.newProject"), primary: true, modal: true },
        ],
      })}
      <div class="mini-kpi-grid projects-kpi-grid">
        <div class="mini-kpi-card"><span class="mini-label">${t("projects.readyForPairing")}</span><strong>${readyProjects}</strong></div>
        <div class="mini-kpi-card"><span class="mini-label">${t("projects.activeAgents")}</span><strong>${activeAgents}</strong></div>
        <div class="mini-kpi-card"><span class="mini-label">${t("projects.negativeToday")}</span><strong>${totalNegatives}</strong></div>
      </div>
      <div class="workspace-toolbar projects-toolbar-shell">
        <div class="filter-row filter-row-compact">
          <div class="search-shell search-shell-compact">
            <span aria-hidden="true">${t("common.search")}</span>
            <input type="text" value="" placeholder="${t("projects.searchPlaceholder")}" />
          </div>
          <div class="select-shell"><select><option>${t("common.statusAll")}</option><option>${t("status.healthy")}</option><option>${t("status.needsReview")}</option><option>${t("status.scaling")}</option></select></div>
          <div class="select-shell"><select><option>${t("common.keeperAll")}</option><option>${t("status.active")}</option><option>${t("status.needsSetup")}</option></select></div>
        </div>
        <div class="results-meta">${t("common.sortedRecent")}</div>
      </div>
      <div class="projects-list">
        <div class="projects-list-header">
          <div class="table-header">${t("common.project")}</div>
          <div class="table-header">${t("common.signals")}</div>
          <div class="table-header">${t("common.setup")}</div>
          <div class="table-header">${t("common.activity")}</div>
          <div class="table-header">${t("common.actions")}</div>
        </div>
        ${projects.map((project) => `
          <article class="projects-list-row ${project.id === currentProjectId ? "is-current" : ""}">
            <div class="projects-list-main">
              <div class="projects-list-main-top">
                <div class="projects-list-title-block">
                  <div class="project-home-title-row">
                    <a class="surface-title projects-list-title-link" href="project-detail.html?project=${project.id}">${project.projectName}</a>
                    ${badgeMarkup(project.status)}
                  </div>
                  <p class="surface-copy projects-list-summary" data-tooltip="${escapeHtml(lt(project.summary))}">${escapeHtml(lt(project.summary))}</p>
                </div>
                <div class="projects-list-statuses">
                  ${project.id === currentProjectId ? `<span class="projects-current-chip">${t("common.currentProject")}</span>` : ""}
                  ${badgeFromTone(project.keeperStatus, project.keeperChannelReady ? "good" : "warn")}
                </div>
              </div>
              <div class="summary-chip-row projects-list-meta">
                <span class="table-mini-chip">project_id ${project.projectId}</span>
                <span class="table-mini-chip">pm_user_id ${project.pmUserId}</span>
                <span class="table-mini-chip">created ${project.createdAt}</span>
              </div>
            </div>
            <div class="projects-list-cell">
              <div class="projects-stat-stack">
                <strong>${t("projects.flagged", { count: project.todayNegativeCount })}</strong>
                <span class="table-subtext">${t("projects.pendingReview", { count: project.pendingFeedbackCount })}</span>
              </div>
            </div>
            <div class="projects-list-cell">
              <div class="projects-stat-stack">
                <strong>${project.keeperChannelReady ? t("projects.keeperPairing") : t("projects.keeperChannel")}</strong>
                <span class="table-subtext">${t("projects.channelsScouts", { channels: project.channelsCount, scouts: project.scoutsCount })}</span>
              </div>
            </div>
            <div class="projects-list-cell">
              <div class="projects-stat-stack">
                <strong>${lt(project.lastActivity)}</strong>
                <span class="table-subtext">${t("projects.activeAgentsCount", { count: project.agentsCount })}</span>
              </div>
            </div>
            <div class="projects-list-actions">
              <a class="projects-action-link is-primary" href="project-detail.html?project=${project.id}">
                <span class="projects-action-icon projects-action-icon-open" aria-hidden="true"></span>
                <span>${t("common.open")}</span>
              </a>
              <a class="projects-action-link" href="audit.html">
                <span class="projects-action-icon projects-action-icon-audit" aria-hidden="true"></span>
                <span>${t("common.audit")}</span>
              </a>
            </div>
          </article>
        `).join("")}
      </div>
    </section>
  `;

  setup.innerHTML = `
    <div class="surface surface-compact">
      <div class="surface-header">
        <div>
          <span class="kicker">${t("projects.platformStatus")}</span>
          <strong class="surface-title">${t("projects.currentHealth")}</strong>
        </div>
        ${badgeFromTone(t("common.healthy"), "good")}
      </div>
      <div class="mini-kpi-grid">
        <div class="mini-kpi-card"><span class="mini-label">DB</span><strong>${ui("healthy", "正常")}</strong></div>
        <div class="mini-kpi-card"><span class="mini-label">${t("projects.activeAgents")}</span><strong>${activeAgents}</strong></div>
        <div class="mini-kpi-card"><span class="mini-label">${t("common.projects")}</span><strong>${projects.length}</strong></div>
      </div>
    </div>
    <div class="surface surface-compact">
      <div class="surface-header">
        <div>
          <span class="kicker">${t("projects.createProject")}</span>
          <strong class="surface-title">${t("projects.newProjectPattern")}</strong>
          <p class="surface-copy">${t("projects.newProjectCopy")}</p>
        </div>
      </div>
      <div class="mock-form-panel">
        <label class="field-shell field-shell-wide">
          <span class="mini-label">${t("page.projects.template")}</span>
          <div class="select-shell select-shell-block"><select><option>${t("page.projects.templateCustom")}</option><option>${t("page.projects.templateRelease")}</option><option>${t("page.projects.templateSupport")}</option></select></div>
        </label>
        <label class="field-shell field-shell-wide">
          <span class="mini-label">project_name</span>
          <input class="text-input" type="text" value="Release Sentinel" />
        </label>
        <label class="field-shell field-shell-wide">
          <span class="mini-label">${t("page.projects.keywords")}</span>
          <input class="text-input" type="text" value="launch issue, regression, escalation" />
        </label>
        <div class="action-row">
          <button class="ghost-button" type="button">${t("common.cancel")}</button>
          <button class="primary-button" type="button" data-open-project-modal>${t("common.createProject")}</button>
        </div>
      </div>
    </div>
    <div class="surface surface-compact">
      <div class="surface-header">
        <div>
          <span class="kicker">${t("projects.setupFlow")}</span>
          <strong class="surface-title">${t("projects.whatTeamsDoNext")}</strong>
        </div>
      </div>
      <div class="checklist-grid">
        <div class="checklist-card"><span class="mini-label">1</span><strong>${t("projects.step1Title")}</strong><p class="surface-copy">${t("projects.step1Copy")}</p></div>
        <div class="checklist-card"><span class="mini-label">2</span><strong>${t("projects.step2Title")}</strong><p class="surface-copy">${t("projects.step2Copy")}</p></div>
        <div class="checklist-card"><span class="mini-label">3</span><strong>${t("projects.step3Title")}</strong><p class="surface-copy">${t("projects.step3Copy")}</p></div>
      </div>
    </div>
  `;
}

function buildMockProjectFromTemplate(templateKey, projectName, keywordsRaw) {
  const slugBase = projectName.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "new-project";
  let slug = slugBase;
  let counter = 2;
  while (projects.some((project) => project.id === slug)) {
    slug = `${slugBase}-${counter}`;
    counter += 1;
  }

  const keywordCount = keywordsRaw.split(",").map((item) => item.trim()).filter(Boolean).length;
  const templateConfig = {
    custom: { status: projectStatusTones.healthy, summary: projectTemplateSeeds.custom.summary },
    release: { status: projectStatusTones.review, summary: projectTemplateSeeds.release.summary },
    support: { status: projectStatusTones.healthy, summary: projectTemplateSeeds.support.summary },
    vip: { status: projectStatusTones.scaling, summary: projectTemplateSeeds.vip.summary },
  }[templateKey] || { status: projectStatusTones.healthy, summary: projectTemplateSeeds.custom.summary };

  return {
    id: slug,
    projectId: `proj_${slug.replace(/-/g, "_")}`,
    name: projectName,
    projectName,
    owner: "TW",
    pmUserId: "terry",
    createdAt: "2026-04-10",
    status: templateConfig.status,
    summary: `${lt(templateConfig.summary)} ${keywordCount > 0
      ? ui(`${keywordCount} keyword signals configured in this mock.`, `这个 Mock 中已配置 ${keywordCount} 个关键词信号。`)
      : ui("No keywords configured yet.", "尚未配置关键词。")}`,
    channelsCount: 0,
    scoutsCount: 0,
    agentsCount: 1,
    todayNegativeCount: 0,
    pendingFeedbackCount: 0,
    keeperStatus: "needs_setup",
    lastActivity: ui("Just now", "刚刚"),
    keeperChannelReady: false,
    setupLabel: ui("Feishu settings needed", "需要飞书设置"),
    pairCommand: `pair ${slug.slice(0, 4).toUpperCase()}-NEW1-MOCK`,
    trend: { labels: ["Apr 04", "Apr 05", "Apr 06", "Apr 07", "Apr 08", "Apr 09", "Apr 10"], values: [0, 0, 0, 1, 0, 1, 0] },
    agents: [
      { name: "Keeper", agentId: `keeper-${slug}`, agentType: "keeper", role: "keeper", status: "pending", note: lt("Awaiting Keeper channel and PM pairing"), tone: "warn" },
    ],
    scouts: [],
    channels: [],
    sessions: [],
    runs: [],
    promptTests: [],
    changes: [
      { title: ui("Project created", "项目已创建"), actor: "TW", time: ui("Just now", "刚刚"), tone: "good", changeType: "manual", triggeredBy: "pm", agentId: `keeper-${slug}`, note: ui("Mock project added from the prototype create flow.", "该 Mock 项目通过原型中的创建流程加入。") },
    ],
    feedback: [
      { title: ui("Setup not started", "尚未开始配置"), priority: ui("Queued", "待处理"), tone: "neutral", note: ui("Configure Feishu Settings, then designate a Keeper channel.", "先配置飞书设置，再指定 Keeper 通道。") },
    ],
    usage: {
      daily: [],
      agents: [],
      sessions: [],
    },
  };
}

function initProjectsModal() {
  const modal = document.getElementById("project-create-modal");
  const form = document.getElementById("project-create-form");
  const template = document.getElementById("project-template");
  const nameInput = document.getElementById("project-name-input");
  const keywordsInput = document.getElementById("project-keywords-input");
  const pageNotice = document.getElementById("projects-page-notice");
  const success = document.getElementById("project-create-success");
  if (!modal || !form || !template || !nameInput || !keywordsInput) return;

  const applyTemplate = (templateKey, force = false) => {
    const seed = projectTemplateSeeds[templateKey] || projectTemplateSeeds.custom;
    if (force || !nameInput.value.trim()) nameInput.value = seed.name;
    if (force || !keywordsInput.value.trim()) keywordsInput.value = seed.keywords;
  };

  const openModal = (mode = "") => {
    modal.hidden = false;
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("modal-open");
    if (mode === "template") {
      applyTemplate(template.value || "custom", false);
      template.focus();
    } else {
      nameInput.focus();
    }
  };

  const closeModal = () => {
    modal.hidden = true;
    modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("modal-open");
  };

  document.body.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    const openButton = event.target.closest("[data-open-project-modal]");
    const closeButton = event.target.closest("[data-close-project-modal]");
    if (openButton) {
      openModal(openButton.dataset.projectModalMode || "");
    }
    if (closeButton) {
      closeModal();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !modal.hidden) closeModal();
  });

  template.addEventListener("change", () => {
    applyTemplate(template.value, true);
  });

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const templateKey = template.value || "custom";
    const projectName = nameInput.value.trim() || projectTemplateSeeds[templateKey].name || ui("New Project", "新项目");
    const project = buildMockProjectFromTemplate(templateKey, projectName, keywordsInput.value.trim());
    projects.unshift(project);
    renderProjectsHome();
    if (pageNotice) {
      pageNotice.textContent = t("projects.noticeCreated", { name: project.projectName });
      pageNotice.hidden = false;
    }
    if (success) {
      success.textContent = t("projects.successCreated", { name: project.projectName });
      success.hidden = false;
    }
    form.reset();
    template.value = "custom";
    closeModal();
  });
}

function projectWorkspaceOverview(project) {
  const keeperChannel = project.channels.find((channel) => channel.keeper) || project.channels[0];
  return `
    <div class="module-stack">
      ${workspaceViewHeader({
        kicker: t("project.overview"),
        title: project.name,
        copy: ui("Project-level setup, Keeper pairing, and operational signals in one compact workspace view.", "在一个紧凑的工作区视图中集中查看项目配置、Keeper 配对与运营信号。"),
        actions: [
          { label: t("project.sessions"), target: "sessions" },
          { label: t("project.runs"), target: "runs" },
          { label: t("project.settings"), target: "settings" },
        ],
      })}
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Project setup order", "项目配置顺序")}</span>
            <strong class="surface-title">${project.name}${ui(" workspace", " 工作区")}</strong>
            <p class="surface-copy">${ui("This view mirrors the real handoff order: Feishu settings first, Keeper channel next, Keeper pairing after that, and Scouts as optional extensions.", "这个视图对应真实交付顺序：先配置飞书设置，再确定 Keeper 通道，然后完成 Keeper 配对，最后按需扩展 Scout。")}</p>
          </div>
        </div>
        <div class="mini-kpi-grid project-home-meta-grid">
          <div class="mini-kpi-card"><span class="mini-label">project_name</span><strong>${project.name}</strong></div>
          <div class="mini-kpi-card"><span class="mini-label">project_id</span><strong>${project.projectId}</strong></div>
          <div class="mini-kpi-card"><span class="mini-label">keeper_status</span><strong>${lt(project.keeperStatus)}</strong></div>
        </div>
        <div class="checklist-grid project-setup-grid">
          <div class="checklist-card ${project.channelsCount > 0 ? "is-complete" : ""}"><span class="mini-label">${ui("1. Feishu settings", "1. 飞书设置")}</span><strong>${ui(`${project.channelsCount} channels configured`, `${project.channelsCount} 个通道已配置`)}</strong><p class="surface-copy">${ui("Project Feishu Settings hold channel_id, feishu_app_id, and Keeper channel designation.", "项目飞书设置中会保存 channel_id、feishu_app_id 以及 Keeper 通道标记。")}</p></div>
          <div class="checklist-card ${project.keeperChannelReady ? "is-complete" : "is-pending"}"><span class="mini-label">${ui("2. Keeper channel", "2. Keeper 通道")}</span><strong>${project.keeperChannelReady ? keeperChannel.label : ui("Action needed", "需要处理")}</strong><p class="surface-copy">${ui("Exactly one PM-facing channel should be marked is_keeper.", "必须且只能有一个面向 PM 的通道被标记为 is_keeper。")}</p></div>
          <div class="checklist-card ${project.keeperChannelReady ? "is-ready" : "is-pending"}"><span class="mini-label">${ui("3. Keeper pairing", "3. Keeper 配对")}</span><strong>${project.keeperChannelReady ? ui("Ready to pair", "可开始配对") : ui("Blocked by channel setup", "受通道配置阻塞")}</strong><p class="surface-copy">${ui("Generate and send the one-time pair command only after the Keeper channel is designated.", "只有在 Keeper 通道确定后，才生成并发送一次性配对命令。")}</p></div>
        </div>
      </section>

      <section class="module-grid module-grid-2">
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${ui("Feishu settings", "飞书设置")}</span>
              <strong class="surface-title">${ui("Keeper channel preview", "Keeper 通道预览")}</strong>
            </div>
          </div>
          <div class="key-list">
            <div class="key-row"><span class="mini-label">label</span><strong>${keeperChannel.label}</strong></div>
            <div class="key-row"><span class="mini-label">channel_id</span><strong>${keeperChannel.channelId}</strong></div>
            <div class="key-row"><span class="mini-label">feishu_app_id</span><strong>${keeperChannel.feishuAppId}</strong></div>
            <div class="key-row"><span class="mini-label">is_keeper</span><strong>${formatBoolean(keeperChannel.keeper)}</strong></div>
          </div>
        </div>

        <div class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Keeper pairing", "Keeper 配对")}</span>
            <strong class="surface-title">${ui("Send this exact command", "发送这条精确命令")}</strong>
            <p class="surface-copy">${ui("Pairing is project-specific, uses the Keeper channel, and stays separate from platform invite codes.", "配对命令是项目级的，会使用 Keeper 通道，并与平台邀请码保持隔离。")}</p>
          </div>
        </div>
        <div class="pairing-panel">
          <div class="pairing-command">${project.pairCommand}</div>
          <div class="key-list">
            <div class="key-row"><span class="mini-label">project_id</span><strong>${project.projectId}</strong></div>
            <div class="key-row"><span class="mini-label">${ui("Keeper channel", "Keeper 通道")}</span><strong>${keeperChannel.label}</strong></div>
          </div>
          <div class="action-row">
            <button class="primary-button" type="button">${ui("Copy command", "复制命令")}</button>
            <button class="ghost-button" type="button">${ui("Generate new code", "生成新代码")}</button>
          </div>
        </div>
        </div>
      </section>

      <section class="module-grid module-grid-2">
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${ui("Agents", "Agents")}</span>
              <strong class="surface-title">${ui("Registered agents", "已注册 Agent")}</strong>
            </div>
          </div>
          ${tableMarkup([ui("Name", "名称"), "agent_id", "agent_type", ui("status", "状态")], project.agents.map((agent) => [
            `<strong class="table-primary">${agent.name}</strong><div class="table-subtext">${lt(agent.note)}</div>`,
            agent.agentId,
            agent.agentType,
            badgeFromTone(agent.status, toneForRunStatus(agent.status)),
          ]), { rowClass: "prototype-table prototype-table-4" })}
        </div>

        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${ui("Scouts", "Scouts")}</span>
              <strong class="surface-title">${ui("Scout bindings", "Scout 绑定")}</strong>
            </div>
          </div>
          ${tableMarkup(["group_name", "channel_id", ui("type", "类型"), ui("status", "状态")], project.scouts.map((scout) => [
            `<strong class="table-primary">${scout.groupName}</strong><div class="table-subtext">${lt(scout.skills)}</div>`,
            scout.channelId,
            scout.type,
            badgeFromTone(scout.status, toneForRunStatus(scout.status)),
          ]), { rowClass: "prototype-table prototype-table-4" })}
        </div>
      </section>

      <section class="module-grid module-grid-2">
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${ui("Negative trend", "负向趋势")}</span>
              <strong class="surface-title">${ui("Recent signal volume", "近期信号量")}</strong>
            </div>
          </div>
          <div id="project-trend-chart" class="chart-shell chart-card"></div>
        </div>
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${ui("Pending feedback", "待处理反馈")}</span>
              <strong class="surface-title">${ui("Needs PM attention", "需要 PM 关注")}</strong>
            </div>
          </div>
          <div class="queue-list queue-list-compact">
            ${project.feedback.map((item) => `
              <div class="queue-item">
                <div class="priority-badge ${item.tone}">${lt(item.priority)}</div>
                <div>
                  <strong class="list-title">${lt(item.title)}</strong>
                  <p class="queue-copy">${lt(item.note)}</p>
                </div>
              </div>
            `).join("")}
          </div>
        </div>
      </section>

      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Recent changes", "最近变更")}</span>
            <strong class="surface-title">${ui("Project audit highlights", "项目审计摘要")}</strong>
          </div>
        </div>
        <div class="queue-list queue-list-compact">
          ${project.changes.map((change) => `
            <div class="inline-card">
              <div class="inline-copy">
                <span class="inline-label">${lt(change.triggeredBy)} / ${lt(change.time)}</span>
                <strong>${lt(change.title)}</strong>
                  <p class="surface-copy">${lt(change.note)}</p>
                <p class="table-subtext">${change.changeType} / ${change.agentId}</p>
              </div>
                ${badgeFromTone(change.tone === "good" ? t("common.logged") : change.tone === "warn" ? t("common.review") : t("common.tracked"), change.tone)}
              </div>
            `).join("")}
          </div>
      </section>
    </div>
  `;
}

function projectWorkspaceSessions(project) {
  return `
    <div class="module-stack">
      ${workspaceViewHeader({
        kicker: t("project.sessions"),
        title: t("project.sessions"),
        copy: ui(`Keeper and Scout conversation transcripts for ${project.name}.`, `${project.name} 的 Keeper 与 Scout 会话记录。`),
        actions: [
          { label: t("common.open"), target: "overview" },
          { label: t("project.prompts"), target: "prompts" },
        ],
      })}
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Keeper web chat", "Keeper Web 会话")}</span>
            <strong class="surface-title">${ui("Start a Keeper web chat", "发起 Keeper Web 会话")}</strong>
            <p class="surface-copy">${ui("The real dashboard can create dashboard-native Keeper chats in addition to Feishu private and group conversations.", "真实后台除了飞书私聊与群聊外，也可以创建后台原生的 Keeper 会话。")}</p>
          </div>
        </div>
        <div class="mock-form-panel">
          <label class="field-shell field-shell-wide">
            <span class="mini-label">${ui("First message", "首条消息")}</span>
            <textarea class="text-area" rows="3" placeholder="${ui("Ask Keeper to review a change, create a Scout, or explain a run trace...", "让 Keeper 复核某个变更、创建 Scout，或解释一次运行 Trace...")}"></textarea>
          </label>
          <div class="action-row">
            <button class="primary-button" type="button">${ui("Start chat", "开始会话")}</button>
            <button class="ghost-button" type="button">${ui("Use sample prompt", "使用示例提示词")}</button>
          </div>
        </div>
      </section>

      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Session filters", "会话筛选")}</span>
            <strong class="surface-title">${ui("Stored sessions", "已存储会话")}</strong>
          </div>
        </div>
        <div class="workspace-toolbar">
          <div class="filter-row filter-row-compact">
            <div class="select-shell"><select><option>${ui("Source: all", "来源：全部")}</option><option>web</option><option>feishu_private</option><option>feishu_group</option></select></div>
            <div class="select-shell"><select><option>${ui("Agent: all", "Agent：全部")}</option>${project.agents.map((agent) => `<option>${agent.agentType} / ${agent.agentId}</option>`).join("")}</select></div>
          </div>
          <div class="results-meta">${ui(`${project.sessions.length} stored sessions`, `${project.sessions.length} 个已存储会话`)}</div>
        </div>
        ${tableMarkup(["session_id", "source", "agent_role", "agent_id", "message_count", "last_trace_id"], project.sessions.map((session) => [
          `<strong class="table-primary">${session.sessionId}</strong><div class="table-subtext">${ui(`${session.counterparty} / started ${session.startedAt} / active ${session.lastActive}`, `${session.counterparty} / 开始于 ${session.startedAt} / 最近活跃 ${lt(session.lastActive)}`)}</div>`,
          session.source,
          session.role,
          session.agentId,
          String(session.messages),
          session.traceId,
        ]), { rowClass: "prototype-table prototype-table-6" })}
      </section>
    </div>
  `;
}

function projectWorkspaceRuns(project) {
  return `
    <div class="module-stack">
      ${workspaceViewHeader({
        kicker: t("project.runs"),
        title: t("project.runs"),
        copy: ui(`Runtime executions for ${project.name}, with prompt, tool, and trace visibility.`, `${project.name} 的运行执行记录，包含 Prompt、工具与 Trace 可见性。`),
        actions: [
          { label: t("common.open"), target: "overview" },
          { label: t("common.audit"), href: "audit.html" },
        ],
      })}
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Run filters", "运行筛选")}</span>
            <strong class="surface-title">${ui("Runtime executions", "运行执行")}</strong>
          </div>
        </div>
        <div class="workspace-toolbar">
          <div class="filter-row filter-row-compact">
            <div class="select-shell"><select><option>${ui("Agent: all", "Agent：全部")}</option>${project.agents.map((agent) => `<option>${agent.agentType} / ${agent.agentId}</option>`).join("")}</select></div>
            <div class="select-shell"><select><option>${ui("Status: all", "状态：全部")}</option><option>completed</option><option>running</option><option>failed</option></select></div>
          </div>
          <div class="results-meta">${ui(`${project.runs.length} visible runs`, `${project.runs.length} 条可见运行`)}</div>
        </div>
        ${tableMarkup(["run_id", "status", "agent_id", "invocation_source", "sender_name", "trace_id"], project.runs.map((run) => [
          `<strong class="table-primary">${run.runId}</strong><div class="table-subtext">${ui(`started ${run.startedAt} / ${run.tokens} / ${run.llmCalls} llm_calls / ${run.toolCalls} tool_calls`, `开始于 ${run.startedAt} / ${run.tokens} / ${run.llmCalls} 次 llm_calls / ${run.toolCalls} 次 tool_calls`)}</div>`,
          badgeFromTone(run.status, toneForRunStatus(run.status)),
          run.agentId,
          run.source,
          run.sender,
          run.traceId,
        ]), { rowClass: "prototype-table prototype-table-6" })}
      </section>
    </div>
  `;
}

function projectWorkspacePrompts(project) {
  const selected = project.promptTests[0];
  return `
    <div class="module-stack">
      ${workspaceViewHeader({
        kicker: t("project.prompts"),
        title: t("project.prompts"),
        copy: ui(`Compare production and candidate prompts, inspect deltas, and record approval decisions for ${project.name}.`, `对比 ${project.name} 的生产 Prompt 与候选 Prompt，检查差异并记录审批结果。`),
        actions: [
          { label: t("common.open"), target: "overview" },
          { label: t("project.settings"), target: "settings" },
        ],
      })}
      <div class="module-grid module-grid-2">
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Prompt review workspace", "Prompt Review 工作区")}</span>
            <strong class="surface-title">${ui("Review queue", "复核队列")}</strong>
            <p class="surface-copy">${ui("Approval and rejection decisions stay inside the dedicated prompt review workspace.", "批准与拒绝决策会保留在专用的 Prompt Review 工作区中。")}</p>
          </div>
        </div>
        <div class="list-stack">
          ${project.promptTests.map((test, index) => `
            <article class="list-card ${index === 0 ? "is-selected" : ""}">
              <div class="list-card-top">
                <strong>${lt(test.title)}</strong>
                ${badgeFromTone(t(test.status === "pending" ? "common.pending" : "common.approved"), test.status === "pending" ? "warn" : "good")}
              </div>
              <div class="surface-copy">${lt(test.summary)}</div>
              <div class="list-card-meta">${test.testId} / ${test.shadowPrompt}</div>
              <div class="list-card-meta">${ui(`Baseline ${test.baseline} / Candidate ${test.candidate}`, `生产版本 ${test.baseline} / 候选版本 ${test.candidate}`)}</div>
            </article>
          `).join("")}
        </div>
      </section>
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Selected test", "当前测试")}</span>
            <strong class="surface-title">${lt(selected.title)}</strong>
            <p class="surface-copy">${lt(selected.note)}</p>
          </div>
        </div>
        <div class="key-list">
          <div class="key-row"><span class="mini-label">test_id</span><strong>${selected.testId}</strong></div>
          <div class="key-row"><span class="mini-label">shadow_prompt</span><strong>${selected.shadowPrompt}</strong></div>
          <div class="key-row"><span class="mini-label">status</span><strong>${lt(selected.status)}</strong></div>
          <div class="key-row"><span class="mini-label">project_id</span><strong>${project.projectId}</strong></div>
        </div>
        <div class="review-compare-grid">
          <div class="compare-card"><span class="mini-label">${ui("Production", "生产版本")}</span><strong>${selected.baseline}</strong><p class="surface-copy">${ui("Current approved prompt score.", "当前已批准 Prompt 的分数。")}</p></div>
          <div class="compare-card"><span class="mini-label">${ui("Candidate", "候选版本")}</span><strong>${selected.candidate}</strong><p class="surface-copy">${ui("New prompt under review.", "正在复核的新 Prompt。")}</p></div>
        </div>
        <div class="action-row">
          <button class="primary-button" type="button">${ui("Approve", "批准")}</button>
          <button class="ghost-button" type="button">${ui("Reject", "拒绝")}</button>
        </div>
      </section>
      </div>
    </div>
  `;
}

function projectWorkspaceSettings(project) {
  const keeperChannel = project.channels.find((channel) => channel.keeper) || project.channels[0];
  return `
    <div class="module-stack">
      ${workspaceViewHeader({
        kicker: t("project.settings"),
        title: t("project.settings"),
        copy: ui(`Channel setup, Keeper designation, and Scout bindings for ${project.name}.`, `${project.name} 的通道配置、Keeper 指定与 Scout 绑定。`),
        actions: [
          { label: t("common.open"), target: "overview" },
          { label: ui("Keeper Pairing", "Keeper 配对"), target: "overview" },
        ],
      })}
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Setup progress", "配置进度")}</span>
            <strong class="surface-title">${ui("Project Settings", "项目设置")}</strong>
            <p class="surface-copy">${ui("Channel setup, Keeper channel selection, and Scout bindings live in the project settings workflow.", "通道配置、Keeper 通道选择与 Scout 绑定都集中在项目设置流程里。")}</p>
          </div>
        </div>
        <div class="checklist-grid project-setup-grid">
          <div class="checklist-card is-complete"><span class="mini-label">${ui("1. Feishu settings", "1. 飞书设置")}</span><strong>${ui(`${project.channels.length} channels configured`, `${project.channels.length} 个通道已配置`)}</strong><p class="surface-copy">${ui("Project-level Feishu Channels remain separate from the platform GatewayBot.", "项目级飞书通道与平台 GatewayBot 保持隔离。")}</p></div>
          <div class="checklist-card ${project.keeperChannelReady ? "is-complete" : "is-pending"}"><span class="mini-label">${ui("2. Keeper channel", "2. Keeper 通道")}</span><strong>${project.keeperChannelReady ? keeperChannel.label : ui("Missing", "缺失")}</strong><p class="surface-copy">${ui("Choose one channel as the Keeper channel before pairing a PM account.", "在配对 PM 账号前，需要先选择一个 Keeper 通道。")}</p></div>
          <div class="checklist-card"><span class="mini-label">${ui("3. Scouts", "3. Scouts")}</span><strong>${ui(`${project.scouts.length} active`, `${project.scouts.length} 个已启用`)}</strong><p class="surface-copy">${ui("Scouts are optional but route-specific.", "Scout 是可选的，但会绑定到具体路由。")}</p></div>
        </div>
      </section>
      <section class="module-grid module-grid-2">
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${ui("Feishu Channels", "飞书通道")}</span>
              <strong class="surface-title">${ui("Configured channel records", "已配置通道记录")}</strong>
            </div>
          </div>
          ${tableMarkup(["label", "channel_id", "feishu_app_id", "is_keeper"], project.channels.map((channel) => [
            `<strong class="table-primary">${channel.label}</strong><div class="table-subtext">${ui("Scouts", "Scouts")}: ${lt(channel.scouts)}</div>`,
            channel.channelId,
            channel.feishuAppId,
            formatBoolean(channel.keeper),
          ]), { rowClass: "prototype-table prototype-table-4" })}
        </div>
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${ui("Keeper channel", "Keeper 通道")}</span>
              <strong class="surface-title">${ui("Current Keeper routing", "当前 Keeper 路由")}</strong>
            </div>
          </div>
          <div class="key-list">
            <div class="key-row"><span class="mini-label">label</span><strong>${keeperChannel.label}</strong></div>
            <div class="key-row"><span class="mini-label">channel_id</span><strong>${keeperChannel.channelId}</strong></div>
            <div class="key-row"><span class="mini-label">feishu_app_id</span><strong>${keeperChannel.feishuAppId}</strong></div>
            <div class="key-row"><span class="mini-label">is_keeper</span><strong>${formatBoolean(keeperChannel.keeper)}</strong></div>
          </div>
        </div>
      </section>
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${ui("Scouts", "Scouts")}</span>
            <strong class="surface-title">${ui("Bound groups", "已绑定群组")}</strong>
          </div>
        </div>
        ${tableMarkup(["group_name", "channel_id", "type", "status"], project.scouts.map((scout) => [
            `<strong class="table-primary">${scout.groupName}</strong><div class="table-subtext">${scout.channel}</div>`,
            scout.channelId,
            scout.type,
            badgeFromTone(scout.status, toneForRunStatus(scout.status)),
          ]), { rowClass: "prototype-table prototype-table-4" })}
      </section>
    </div>
  `;
}

function projectWorkspaceUsage(project) {
  const inputTokens = project.usage.daily.reduce((sum, row) => sum + parseMetricNumber(row[2]), 0);
  const outputTokens = project.usage.daily.reduce((sum, row) => sum + parseMetricNumber(row[3]), 0);
  const totalTokens = inputTokens + outputTokens;
  return `
    <div class="module-stack">
      ${workspaceViewHeader({
        kicker: t("project.usage"),
        title: t("project.usage"),
        copy: ui(`Token usage by model, agent, and session for ${project.name}.`, `${project.name} 按模型、Agent 与会话维度的 Token 用量。`),
        actions: [
          { label: "7d", primary: false },
          { label: "14d", primary: false },
          { label: "30d", primary: true },
        ],
      })}
      <section class="stats-grid stats-grid-overview stats-grid-project-usage">
        <div class="stat-card stat-card-compact"><span class="stat-label">${ui("Input tokens", "输入 Token")}</span><span class="stat-value">${formatWholeNumber(inputTokens)}</span><div class="stat-note">${t("common.visibleRange")}</div></div>
        <div class="stat-card stat-card-compact"><span class="stat-label">${ui("Output tokens", "输出 Token")}</span><span class="stat-value">${formatWholeNumber(outputTokens)}</span><div class="stat-note">${t("common.visibleRange")}</div></div>
        <div class="stat-card stat-card-compact"><span class="stat-label">${ui("Total tokens", "总 Token")}</span><span class="stat-value">${formatWholeNumber(totalTokens)}</span><div class="stat-note">${t("common.allAgents")}</div></div>
      </section>
      <section class="module-grid module-grid-2">
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${t("page.usage.title")}</span>
              <strong class="surface-title">${ui("Daily Usage by Model", "按模型的日用量")}</strong>
            </div>
          </div>
          ${tableMarkup([currentLocale === "zh" ? "日期" : "Date", currentLocale === "zh" ? "模型" : "Model", currentLocale === "zh" ? "输入 Token" : "Input tokens", currentLocale === "zh" ? "输出 Token" : "Output tokens"], project.usage.daily, { rowClass: "prototype-table prototype-table-4" })}
        </div>
        <div class="surface surface-compact">
          <div class="surface-header">
            <div>
              <span class="kicker">${t("page.usage.title")}</span>
              <strong class="surface-title">${ui("Agent Breakdown", "Agent 拆分")}</strong>
            </div>
          </div>
          ${tableMarkup(["agent_id", currentLocale === "zh" ? "模型" : "Model", currentLocale === "zh" ? "请求数" : "Requests", currentLocale === "zh" ? "成本" : "Cost", currentLocale === "zh" ? "总 Token" : "Total tokens"], project.usage.agents, { rowClass: "prototype-table prototype-table-5" })}
        </div>
      </section>
      <section class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${t("page.usage.title")}</span>
            <strong class="surface-title">${ui("Session Breakdown", "会话拆分")}</strong>
          </div>
        </div>
        ${tableMarkup(["session_id", currentLocale === "zh" ? "模型" : "Model", currentLocale === "zh" ? "请求数" : "Requests", currentLocale === "zh" ? "成本" : "Cost", currentLocale === "zh" ? "输入 Token" : "Input tokens", currentLocale === "zh" ? "输出 Token" : "Output tokens"], project.usage.sessions, { rowClass: "prototype-table prototype-table-6" })}
      </section>
    </div>
  `;
}

function renderProjectWorkspace() {
  const title = document.getElementById("detail-project-name");
  const pageTitle = document.getElementById("detail-project-title");
  const subtitle = document.getElementById("detail-project-subtitle");
  const summary = document.getElementById("project-header-summary");
  const viewRoot = document.getElementById("project-view-root");
  const tabButtons = document.querySelectorAll("[data-project-view]");
  if (!title || !pageTitle || !subtitle || !summary || !viewRoot || tabButtons.length === 0) return;

  const project = getProject(pageProjectId);
  let currentView = "overview";
  setRecentProjectId(project.id);

  title.textContent = project.name;
  pageTitle.textContent = project.name;
  subtitle.textContent = lt(project.summary);

  const renderView = () => {
    tabButtons.forEach((button) => {
      button.classList.toggle("is-active", button.dataset.projectView === currentView);
    });

    summary.innerHTML = `
      <span class="table-mini-chip is-accent">${t("project.currentSection", { section: t(projectViewLabels[currentView]) })}</span>
      <span class="table-mini-chip">project_id ${project.projectId}</span>
      <span class="table-mini-chip">${ui("Owner", "负责人")} ${project.owner}</span>
      <span class="table-mini-chip">${ui(`${project.channelsCount} Feishu channels`, `${project.channelsCount} 个飞书通道`)}</span>
      <span class="table-mini-chip">${ui(`${project.scoutsCount} scouts`, `${project.scoutsCount} 个 Scout`)}</span>
      <span class="table-mini-chip">${ui("Last active", "最近活动")} ${lt(project.lastActivity)}</span>
      ${badgeMarkup(project.status)}
    `;

    if (currentView === "overview") {
      viewRoot.innerHTML = projectWorkspaceOverview(project);
      renderLineChart("project-trend-chart", project.trend);
    } else if (currentView === "sessions") {
      viewRoot.innerHTML = projectWorkspaceSessions(project);
    } else if (currentView === "runs") {
      viewRoot.innerHTML = projectWorkspaceRuns(project);
    } else if (currentView === "prompts") {
      viewRoot.innerHTML = projectWorkspacePrompts(project);
    } else if (currentView === "settings") {
      viewRoot.innerHTML = projectWorkspaceSettings(project);
    } else if (currentView === "usage") {
      viewRoot.innerHTML = projectWorkspaceUsage(project);
    }

    viewRoot.querySelectorAll("[data-project-jump]").forEach((button) => {
      button.addEventListener("click", () => {
        currentView = button.dataset.projectJump;
        renderView();
      });
    });
  };

  tabButtons.forEach((button) => {
    button.addEventListener("click", () => {
      currentView = button.dataset.projectView;
      renderView();
    });
  });

  renderView();
}

function initProjectSelectionState() {
  document.body.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    const link = event.target.closest('a[href^="project-detail.html?project="]');
    if (!link) return;
    try {
      const url = new URL(link.getAttribute("href"), window.location.href);
      const projectId = url.searchParams.get("project");
      if (projectId) setRecentProjectId(projectId);
    } catch (error) {
      void error;
    }
  });
}

function renderUsageOverview() {
  const summary = document.getElementById("usage-summary-strip");
  const metrics = document.getElementById("usage-metric-cards");
  const daily = document.getElementById("usage-daily-table");
  const breakdown = document.getElementById("usage-project-table");
  const trend = document.getElementById("usage-trend-chart");
  if (!metrics || !daily || !breakdown || !trend) return;

  if (summary) {
    summary.innerHTML = `
      <div class="mini-kpi-card"><span class="mini-label">${ui("window", "窗口")}</span><strong>${t("usage.windowDays", { days: accountUsage.days })}</strong></div>
      <div class="mini-kpi-card"><span class="mini-label">${t("usage.projects")}</span><strong>${accountUsage.projectRows.length}</strong></div>
      <div class="mini-kpi-card"><span class="mini-label">${t("usage.models")}</span><strong>${new Set(accountUsage.dailyRows.map((row) => row[1])).size}</strong></div>
    `;
  }

  metrics.innerHTML = accountUsage.metrics.map((item) => `
    <div class="stat-card stat-card-compact">
      <span class="stat-label">${lt(item.label)}</span>
      <span class="stat-value">${item.value}</span>
      <div class="stat-note">${t("usage.lastDays", { days: accountUsage.days })}</div>
    </div>
  `).join("");

  daily.innerHTML = tableMarkup([currentLocale === "zh" ? "日期" : "Date", currentLocale === "zh" ? "模型" : "Model", currentLocale === "zh" ? "输入 Token" : "Input tokens", currentLocale === "zh" ? "输出 Token" : "Output tokens"], accountUsage.dailyRows, { rowClass: "prototype-table prototype-table-4 usage-record-table" });
  breakdown.innerHTML = tableMarkup(["project_id", currentLocale === "zh" ? "模型" : "Model", currentLocale === "zh" ? "请求数" : "Requests", currentLocale === "zh" ? "成本" : "Cost", currentLocale === "zh" ? "总 Token" : "Total tokens"], accountUsage.projectRows, { rowClass: "prototype-table prototype-table-5 usage-record-table usage-project-table" });
  renderLineChart("usage-trend-chart", accountUsage.trend, "M");
}

function renderAuditPage() {
  const summary = document.getElementById("audit-summary-cards");
  const table = document.getElementById("audit-records");
  const inspector = document.getElementById("audit-inspector");
  const scopeButtons = document.querySelectorAll("[data-audit-scope]");
  if (!table || !inspector || scopeButtons.length === 0) return;

  let currentScope = "project";
  let currentPage = 1;
  let selectedIndex = 0;
  const pageSize = 2;

  const getRecords = () => auditData[currentScope];
  const getPagedRecords = () => {
    const records = getRecords();
    const totalPages = Math.max(1, Math.ceil(records.length / pageSize));
    const safePage = Math.min(currentPage, totalPages);
    currentPage = safePage;
    const start = (safePage - 1) * pageSize;
    return {
      records,
      totalPages,
      start,
      pageRecords: records.slice(start, start + pageSize),
    };
  };

  const drawInspector = (record) => {
    inspector.innerHTML = `
      <div class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${t("audit.selectedEvent")}</span>
            <strong class="surface-title">${lt(record.event)}</strong>
            <p class="surface-copy">${lt(record.detail)}</p>
          </div>
          ${badgeFromTone(record.tone === "good" ? t("common.logged") : record.tone === "warn" ? t("common.review") : t("common.tracked"), record.tone)}
        </div>
        <div class="key-list">
          <div class="key-row"><span class="mini-label">${ui("Scope", "范围")}</span><strong>${lt(record.scope)}</strong></div>
          <div class="key-row"><span class="mini-label">change_type</span><strong>${record.changeType}</strong></div>
          <div class="key-row"><span class="mini-label">triggered_by</span><strong>${record.triggeredBy}</strong></div>
          <div class="key-row"><span class="mini-label">agent_id</span><strong>${record.agentId}</strong></div>
          <div class="key-row"><span class="mini-label">${ui("Time", "时间")}</span><strong>${lt(record.time)}</strong></div>
        </div>
      </div>
      <div class="surface surface-compact">
        <div class="surface-header">
          <div>
            <span class="kicker">${t("audit.nextAction")}</span>
            <strong class="surface-title">${t("audit.reviewInContext")}</strong>
          </div>
        </div>
        <div class="queue-list queue-list-compact">
          <div class="queue-item"><div class="priority-badge warn">${t("common.review")}</div><div><strong class="list-title">${t("audit.openChangeDetail")}</strong><p class="queue-copy">${t("audit.openChangeDetailCopy")}</p></div></div>
          <div class="queue-item"><div class="priority-badge neutral">${t("common.audit")}</div><div><strong class="list-title">${t("audit.traceActivity")}</strong><p class="queue-copy">${t("audit.traceActivityCopy")}</p></div></div>
        </div>
      </div>
    `;
  };

  const drawTable = () => {
    const { records, totalPages, start, pageRecords } = getPagedRecords();
    if (summary) {
      summary.innerHTML = `
        <div class="mini-kpi-card"><span class="mini-label">${ui("scope", "范围")}</span><strong>${currentScope === "project" ? t("page.audit.projectScope") : t("page.audit.platformScope")}</strong></div>
        <div class="mini-kpi-card"><span class="mini-label">${ui("records", "记录数")}</span><strong>${records.length}</strong></div>
        <div class="mini-kpi-card"><span class="mini-label">${ui("review_needed", "待复核")}</span><strong>${records.filter((record) => record.tone === "warn").length}</strong></div>
      `;
    }
    table.innerHTML = `
      <div class="audit-table-list">
        <div class="table-header-row prototype-table prototype-table-5 audit-record-table">
          <div class="table-header">${currentLocale === "zh" ? "事件" : "Event"}</div>
          <div class="table-header">change_type</div>
          <div class="table-header">triggered_by</div>
          <div class="table-header">${currentLocale === "zh" ? "时间" : "Time"}</div>
          <div class="table-header">agent_id</div>
        </div>
        ${pageRecords.map((record, index) => `
        <div class="table-row prototype-table prototype-table-5 audit-record-table is-interactive ${index === selectedIndex ? "is-active" : ""}" data-audit-row="${index}">
          <div class="table-cell" data-label="${currentLocale === "zh" ? "事件" : "Event"}"><strong class="table-primary">${lt(record.event)}</strong><div class="table-subtext">${lt(record.scope)} / ${lt(record.detail)}</div></div>
          <div class="table-cell" data-label="change_type">${record.changeType}</div>
          <div class="table-cell" data-label="triggered_by">${record.triggeredBy}</div>
          <div class="table-cell" data-label="${currentLocale === "zh" ? "时间" : "Time"}">${lt(record.time)}</div>
          <div class="table-cell" data-label="agent_id">${record.agentId}</div>
        </div>
      `).join("")}
      </div>
      <div class="audit-pagination">
        <div class="results-meta">${t("audit.showing", { from: records.length === 0 ? 0 : start + 1, to: Math.min(start + pageSize, records.length), total: records.length })}</div>
        <div class="audit-pagination-actions">
          <button class="ghost-button" type="button" data-audit-page="prev"${currentPage === 1 ? " disabled" : ""}>${t("common.previous")}</button>
          ${Array.from({ length: totalPages }, (_, index) => `
            <button class="ghost-button ${currentPage === index + 1 ? "is-active" : ""}" type="button" data-audit-page="${index + 1}">${index + 1}</button>
          `).join("")}
          <button class="ghost-button" type="button" data-audit-page="next"${currentPage === totalPages ? " disabled" : ""}>${t("common.next")}</button>
        </div>
      </div>
    `;

    table.querySelectorAll("[data-audit-row]").forEach((row) => {
      row.addEventListener("click", () => {
        selectedIndex = Number(row.dataset.auditRow);
        drawTable();
        drawInspector(getPagedRecords().pageRecords[selectedIndex]);
      });
    });

    table.querySelectorAll("[data-audit-page]").forEach((button) => {
      button.addEventListener("click", () => {
        const action = button.dataset.auditPage;
        if (action === "prev" && currentPage > 1) currentPage -= 1;
        else if (action === "next" && currentPage < totalPages) currentPage += 1;
        else if (action !== "prev" && action !== "next") currentPage = Number(action);
        selectedIndex = 0;
        drawTable();
        drawInspector(getPagedRecords().pageRecords[0]);
      });
    });
  };

  scopeButtons.forEach((button) => {
    button.addEventListener("click", () => {
      currentScope = button.dataset.auditScope;
      currentPage = 1;
      selectedIndex = 0;
      scopeButtons.forEach((item) => item.classList.toggle("is-active", item === button));
      drawTable();
      drawInspector(getPagedRecords().pageRecords[0]);
    });
  });

  scopeButtons[0].classList.add("is-active");
  drawTable();
  drawInspector(getPagedRecords().pageRecords[0]);
}

function initSettingsForm() {
  const form = document.getElementById("settings-password-form");
  const success = document.getElementById("settings-success");
  const error = document.getElementById("settings-error");
  const username = document.getElementById("settings-username");
  const languageSelect = document.getElementById("settings-language-select");
  if (!form || !success || !error || !username) return;

  username.textContent = `${settingsData.username} (${lt(settingsData.role)})`;

  if (languageSelect) {
    languageSelect.innerHTML = LANGUAGE_OPTIONS.map((option) => `
      <option value="${option.code}">${getLanguageLabel(option.code)}</option>
    `).join("");
    languageSelect.value = currentLocale;

    if (languageSelect.dataset.bound !== "true") {
      languageSelect.dataset.bound = "true";
      languageSelect.addEventListener("change", () => {
        setStoredLanguage(languageSelect.value);
        applyLanguage();
      });
    }
  }

  if (form.dataset.bound === "true") return;
  form.dataset.bound = "true";

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const current = document.getElementById("current-password").value;
    const next = document.getElementById("new-password").value;
    const confirm = document.getElementById("confirm-password").value;

    success.hidden = true;
    error.hidden = true;

    if (!current || !next || !confirm) {
      error.textContent = t("settings.fillAll");
      error.hidden = false;
      return;
    }

    if (next !== confirm) {
      error.textContent = t("settings.passwordMismatch");
      error.hidden = false;
      return;
    }

    if (next.length < 8) {
      error.textContent = t("settings.passwordShort");
      error.hidden = false;
      return;
    }

    success.textContent = t("settings.passwordChanged");
    success.hidden = false;
    form.reset();
  });
}

function initPrototypeTooltips() {
  const tooltip = document.createElement("div");
  tooltip.className = "prototype-tooltip";
  tooltip.setAttribute("role", "tooltip");
  tooltip.hidden = true;
  document.body.appendChild(tooltip);

  let activeTarget = null;
  let showFrame = 0;

  const isOverflowing = (element) => {
    const widthOverflow = element.scrollWidth > element.clientWidth + 1;
    const heightOverflow = element.scrollHeight > element.clientHeight + 1;
    return widthOverflow || heightOverflow;
  };

  const positionTooltip = (element) => {
    const rect = element.getBoundingClientRect();
    const tooltipRect = tooltip.getBoundingClientRect();
    const preferredTop = rect.top + window.scrollY - tooltipRect.height - 10;
    const fallbackTop = rect.bottom + window.scrollY + 10;
    const placement = preferredTop > window.scrollY + 8 ? "top" : "bottom";
    const top = placement === "top" ? preferredTop : fallbackTop;
    const minLeft = window.scrollX + 12;
    const maxLeft = window.scrollX + window.innerWidth - tooltipRect.width - 12;
    const centeredLeft = rect.left + window.scrollX + (rect.width - tooltipRect.width) / 2;
    const left = Math.min(Math.max(centeredLeft, minLeft), Math.max(minLeft, maxLeft));

    tooltip.classList.toggle("is-top", placement === "top");
    tooltip.classList.toggle("is-bottom", placement === "bottom");
    tooltip.style.top = `${top}px`;
    tooltip.style.left = `${left}px`;
  };

  const hideTooltip = () => {
    activeTarget = null;
    window.cancelAnimationFrame(showFrame);
    tooltip.classList.remove("is-visible", "is-top", "is-bottom");
    tooltip.hidden = true;
    tooltip.textContent = "";
  };

  const showTooltip = (element) => {
    const text = element.dataset.tooltip;
    if (!text || !isOverflowing(element)) {
      hideTooltip();
      return;
    }

    activeTarget = element;
    tooltip.textContent = text;
    tooltip.hidden = false;
    positionTooltip(element);
    window.cancelAnimationFrame(showFrame);
    showFrame = window.requestAnimationFrame(() => {
      tooltip.classList.add("is-visible");
    });
  };

  document.addEventListener("pointerenter", (event) => {
    const target = event.target.closest("[data-tooltip]");
    if (!target) return;
    showTooltip(target);
  }, true);

  document.addEventListener("pointerleave", (event) => {
    if (!event.target.closest("[data-tooltip]")) return;
    hideTooltip();
  }, true);

  document.addEventListener("focusin", (event) => {
    const target = event.target.closest("[data-tooltip]");
    if (!target) return;
    showTooltip(target);
  });

  document.addEventListener("focusout", (event) => {
    if (!event.target.closest("[data-tooltip]")) return;
    hideTooltip();
  });

  window.addEventListener("scroll", () => {
    if (activeTarget) positionTooltip(activeTarget);
  }, { passive: true });

  window.addEventListener("resize", () => {
    if (activeTarget) positionTooltip(activeTarget);
  });
}

function renderAdminPage() {
  const summary = document.getElementById("admin-summary-cards");
  const queenCards = document.getElementById("admin-queen-cards");
  const runs = document.getElementById("admin-runs-table");
  const users = document.getElementById("admin-users-table");
  const invites = document.getElementById("admin-invite-codes");
  if (!queenCards || !runs || !users || !invites) return;

  if (summary) {
    summary.innerHTML = `
      <div class="mini-kpi-card"><span class="mini-label">${ui("authorized_users", "授权用户")}</span><strong>${adminData.users.length}</strong></div>
      <div class="mini-kpi-card"><span class="mini-label">${ui("pending_activation", "待激活")}</span><strong>${adminData.users.filter((user) => user.status === "pending_activation").length}</strong></div>
      <div class="mini-kpi-card"><span class="mini-label">${ui("active_invites", "活跃邀请码")}</span><strong>${adminData.inviteCodes.filter((code) => code.status === "active").length}</strong></div>
    `;
  }

  queenCards.innerHTML = adminData.queen.cards.map((card) => `
    <div class="mini-kpi-card">
      <span class="mini-label">${lt(card.label)}</span>
      <strong>${lt(card.value)}</strong>
    </div>
  `).join("");

  runs.innerHTML = tableMarkup(["started_at", ui("status", "状态"), ui("duration", "耗时"), "llm_calls", "tool_calls", "trace_id"], adminData.runs.map((run) => [
    run[0],
    lt(run[1]),
    run[2],
    run[3],
    run[4],
    run[5],
  ]), { rowClass: "prototype-table prototype-table-6 admin-record-table" });
  users.innerHTML = tableMarkup([currentLocale === "zh" ? "用户名" : "Username", currentLocale === "zh" ? "角色" : "Role", currentLocale === "zh" ? "状态" : "Status", currentLocale === "zh" ? "飞书绑定" : "Feishu binding", currentLocale === "zh" ? "邀请人" : "Invited by"], adminData.users.map((user) => [
    user.username,
    lt(user.role),
    badgeFromTone(userStatusLabel(user.status), toneForUserStatus(user.status)),
    `${lt(user.feishuBinding)} / ${user.feishuId}`,
    lt(user.invitedBy),
  ]), { rowClass: "prototype-table prototype-table-5 admin-record-table" });

  invites.innerHTML = adminData.inviteCodes.map((code) => `
    <article class="list-card admin-invite-card">
      <div class="list-card-top">
        <strong class="font-mono">${ui("invite code", "邀请码")} ${code.code}</strong>
        ${badgeFromTone(code.status, code.status === "active" ? "good" : code.status === "used" ? "neutral" : "warn")}
      </div>
      <div class="surface-copy">${lt(code.note)}</div>
      <div class="list-card-meta">${lt(code.expires)} / ${ui("activation_mode", "激活方式")} ${lt(code.activationMode)}</div>
    </article>
  `).join("");
}

setActiveNav();
currentLocale = getStoredLanguage() || getBrowserLanguage();
initSidebarToggle();
initProjectsModal();
initProjectSelectionState();
initPrototypeTooltips();
applyLanguage();
