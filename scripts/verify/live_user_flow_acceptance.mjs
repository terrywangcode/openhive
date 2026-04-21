import fs from 'node:fs/promises';
import { writeFileSync } from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = process.env.HIVE_REPO_ROOT ?? path.resolve(scriptDir, '..', '..');
const require = createRequire(path.join(repoRoot, 'web/package.json'));
const { chromium } = require('@playwright/test');
const apiBaseUrl = process.env.HIVE_API_BASE_URL ?? 'http://127.0.0.1:8080';
const dashboardBaseUrl = process.env.HIVE_DASHBOARD_BASE_URL ?? 'http://localhost:3000';
const sandboxBaseUrl = process.env.HIVE_SANDBOX_URL ?? 'http://127.0.0.1:8091';
const adminUsername = process.env.HIVE_LIVE_ACCEPTANCE_ADMIN_USERNAME ?? process.env.HIVE_ADMIN_USERNAME ?? 'admin';
const adminPassword = process.env.HIVE_LIVE_ACCEPTANCE_ADMIN_PASSWORD ?? process.env.HIVE_ADMIN_PASSWORD ?? 'admin123';

const now = Date.now();
const runId = `live-user-flow-${now}`;
const logsDir = path.join(repoRoot, '.artifacts/logs/live_acceptance');
const screenshotsDir = path.join(repoRoot, '.artifacts/screenshots/live_acceptance');
const workspaceRoot = path.join(repoRoot, '.artifacts/live_acceptance', runId);
const summaryPath = path.join(logsDir, `${runId}.json`);
const failurePath = path.join(logsDir, `${runId}-failure.json`);

const summary = {
  run_id: runId,
  started_at: new Date().toISOString(),
  checks: {},
  admin: {},
  activation: {},
  project: {},
  keeper: {},
  dev_tasks: {},
  auth: {},
  screenshots: {},
};

function run(cmd, args, cwd) {
  const result = spawnSync(cmd, args, {
    cwd,
    encoding: 'utf8',
    maxBuffer: 20 * 1024 * 1024,
  });
  if (result.status !== 0) {
    throw new Error(`Command failed: ${cmd} ${args.join(' ')}\nstdout:\n${result.stdout}\nstderr:\n${result.stderr}`);
  }
  return result.stdout;
}

async function ensureDir(dir) {
  await fs.mkdir(dir, { recursive: true });
}

async function writeJson(filePath, payload) {
  await ensureDir(path.dirname(filePath));
  await fs.writeFile(filePath, JSON.stringify(payload, null, 2));
}

function cookieHeaderFromResponse(response) {
  const setCookies = typeof response.headers.getSetCookie === 'function'
    ? response.headers.getSetCookie()
    : [];
  return setCookies.map((value) => value.split(';', 1)[0]).join('; ');
}

async function requestJson(url, { method = 'GET', cookie = '', body = undefined } = {}) {
  try {
    const response = await fetch(url, {
      method,
      headers: {
        ...(cookie ? { cookie } : {}),
        ...(body ? { 'content-type': 'application/json' } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      redirect: 'manual',
    });
    const text = await response.text();
    const parsed = text ? JSON.parse(text) : null;
    return {
      ok: response.ok,
      status: response.status,
      body: parsed,
      cookie: cookieHeaderFromResponse(response),
    };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    throw new Error(`Request to ${url} failed: ${message}`);
  }
}

function makeWorkspace(workspaceDir, initialContent) {
  run('git', ['init'], workspaceDir);
  run('git', ['config', 'user.name', 'Live Acceptance'], workspaceDir);
  run('git', ['config', 'user.email', 'live-acceptance@example.com'], workspaceDir);
  const trackedFile = path.join(workspaceDir, 'tracked.txt');
  writeFileSync(trackedFile, initialContent, 'utf8');
  run('git', ['add', 'tracked.txt'], workspaceDir);
  run('git', ['commit', '-m', 'Initial fixture'], workspaceDir);
  return { workspaceDir, trackedFile };
}

function archiveWorkspaceB64(workspaceDir) {
  const tar = spawnSync('tar', ['-czf', '-', '-C', workspaceDir, '.'], {
    encoding: null,
    maxBuffer: 20 * 1024 * 1024,
  });
  if (tar.status !== 0) {
    throw new Error(`tar failed: ${String(tar.stderr)}`);
  }
  return Buffer.from(tar.stdout).toString('base64');
}

async function requestProjectJson(cookie, projectId, suffix) {
  return requestJson(`${apiBaseUrl}/api/projects/${projectId}${suffix}`, { cookie });
}

async function pageJson(page, url, options = {}) {
  return page.evaluate(async ({ url, options }) => {
    const response = await fetch(url, {
      method: options.method ?? 'GET',
      headers: options.body ? { 'content-type': 'application/json' } : undefined,
      body: options.body ? JSON.stringify(options.body) : undefined,
      credentials: 'include',
    });
    const text = await response.text();
    return {
      status: response.status,
      ok: response.ok,
      body: text ? JSON.parse(text) : null,
    };
  }, { url, options });
}

async function waitForTask(adminCookie, projectId, taskId, terminalStatuses) {
  let last = null;
  for (let attempt = 0; attempt < 360; attempt += 1) {
    const result = await requestProjectJson(adminCookie, projectId, `/dev-tasks/${taskId}`);
    if (!result.ok) {
      throw new Error(`Failed to fetch dev task ${taskId}: ${result.status}`);
    }
    last = result.body;
    if (terminalStatuses.includes(last.status)) {
      return last;
    }
    await delay(2000);
  }
  throw new Error(`Task ${taskId} did not reach one of ${terminalStatuses.join(', ')}. Last status: ${last?.status}`);
}

async function decideTaskInDashboard(page, {
  projectId,
  taskId,
  approved,
  screenshotPath = null,
}) {
  const buttonLabel = approved ? /Approve patch/i : /Reject patch/i;
  await page.goto(`/projects/${projectId}/dev-tasks`, { waitUntil: 'networkidle' });

  const row = page.locator(`button:has-text("${taskId}")`).first();
  if (await row.count()) {
    await row.click();
  }

  const actionButton = page.getByRole('button', { name: buttonLabel });
  await actionButton.waitFor({ timeout: 30000 });
  if (screenshotPath) {
    await page.screenshot({ path: screenshotPath, fullPage: true });
  }

  const approvalResponsePromise = page.waitForResponse((response) => (
    response.request().method() === 'POST'
    && response.url().includes(`/api/projects/${projectId}/dev-tasks/${taskId}/approval`)
  ));

  await actionButton.click();
  const approvalResponse = await approvalResponsePromise;
  const approvalText = await approvalResponse.text();
  if (approvalResponse.status() !== 200) {
    throw new Error(
      `${approved ? 'Approve' : 'Reject'} request failed with status ${approvalResponse.status()}: ${approvalText}`,
    );
  }

  const decisionBody = approvalText ? JSON.parse(approvalText) : null;
  const expectedStatus = approved ? 'applied' : 'rejected';
  if (decisionBody?.status !== expectedStatus) {
    throw new Error(
      `${approved ? 'Approve' : 'Reject'} request returned unexpected status: ${decisionBody?.status}`,
    );
  }

  return decisionBody;
}


async function waitForKeeperSession(page, projectId, minimumAssistantMessages) {
  let lastSessions = null;
  let lastDetail = null;
  for (let attempt = 0; attempt < 180; attempt += 1) {
    const sessionsResult = await pageJson(page, `/api/projects/${projectId}/sessions?source=web_direct&limit=20`);
    if (sessionsResult.ok && Array.isArray(sessionsResult.body) && sessionsResult.body.length > 0) {
      lastSessions = sessionsResult.body;
      const sessionId = sessionsResult.body[0].session_id;
      const sessionDetail = await pageJson(page, `/api/projects/${projectId}/sessions/${sessionId}`);
      if (sessionDetail.ok) {
        lastDetail = sessionDetail.body;
        const assistantCount = (sessionDetail.body?.messages ?? []).filter((message) => message.role === 'assistant').length;
        if (assistantCount >= minimumAssistantMessages) {
          return { sessions: lastSessions, detail: lastDetail };
        }
      }
    }
    await delay(1000);
  }
  throw new Error(`Keeper session did not reach ${minimumAssistantMessages} assistant messages. Last sessions: ${JSON.stringify(lastSessions)} Last detail: ${JSON.stringify(lastDetail)}`);
}

async function waitForFileContent(filePath, expected) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const content = await fs.readFile(filePath, 'utf8');
    if (content === expected) {
      return content;
    }
    await delay(250);
  }
  return fs.readFile(filePath, 'utf8');
}

async function clickFirst(page, labels) {
  for (const label of labels) {
    const locator = page.getByRole('button', { name: label });
    if (await locator.count()) {
      await locator.first().click();
      return String(label);
    }
  }
  throw new Error(`No matching button found for labels: ${labels.map(String).join(', ')}`);
}


async function clickProjectCreationButton(page) {
  await page.waitForTimeout(1000);
  const buttons = page.locator('button');
  const count = await buttons.count();
  for (let index = 0; index < count; index += 1) {
    const button = buttons.nth(index);
    const text = (await button.innerText().catch(() => '')).trim();
    if (/New project|Create a real project|Create project/i.test(text)) {
      await button.click();
      return text;
    }
  }
  throw new Error('Could not find a project creation button on /projects');
}

async function maybeClick(page, labels) {
  for (const label of labels) {
    const locator = page.getByRole('button', { name: label });
    if (await locator.count()) {
      await locator.first().click();
      return true;
    }
  }
  return false;
}

async function main() {
  await Promise.all([ensureDir(logsDir), ensureDir(screenshotsDir), ensureDir(workspaceRoot)]);

  summary.checks.backend_health = await requestJson(`${apiBaseUrl}/healthz`);
  summary.checks.dashboard_health = await requestJson(`${dashboardBaseUrl}/dashboard-healthz`);
  summary.checks.sandbox_health = await requestJson(`${sandboxBaseUrl}/healthz`);
  if (!summary.checks.backend_health.ok || !summary.checks.dashboard_health.ok || !summary.checks.sandbox_health.ok) {
    throw new Error('One or more live services are unhealthy');
  }

  const adminLogin = await requestJson(`${apiBaseUrl}/api/auth/login`, {
    method: 'POST',
    body: { username: adminUsername, password: adminPassword },
  });
  if (!adminLogin.ok || !adminLogin.cookie) {
    throw new Error(`Admin login failed with status ${adminLogin.status}`);
  }
  summary.admin.login_status = adminLogin.status;

  const tempUsername = `pm_live_${now}`;
  const tempPassword = `Pass-${now}-ok`;
  const displayName = `PM ${now}`;
  const userCreate = await requestJson(`${apiBaseUrl}/api/admin/users`, {
    method: 'POST',
    cookie: adminLogin.cookie,
    body: { username: tempUsername, role: 'pm' },
  });
  if (!userCreate.ok) {
    throw new Error(`Creating temp user failed with status ${userCreate.status}`);
  }
  const activationUrl = userCreate.body.activation_url;
  summary.admin.created_user = userCreate.body.user;
  summary.activation.activation_url = activationUrl;

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ baseURL: dashboardBaseUrl });
  const page = await context.newPage();

  try {
    await page.goto(activationUrl, { waitUntil: 'networkidle' });
    await page.locator('#username').fill(tempUsername);
    await page.locator('#name').fill(displayName);
    await page.locator('#password').fill(tempPassword);
    await page.locator('#confirm-password').fill(tempPassword);
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-01-activate-form.png`), fullPage: true });
    summary.screenshots.activate_form = path.join('.artifacts/screenshots/live_acceptance', `${runId}-01-activate-form.png`);
    await clickFirst(page, [/Activate account/i, /Activate/i]);
    await page.waitForURL(/\/login\?activated=1/, { timeout: 30000 });
    summary.activation.login_redirect = page.url();
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-02-activated-login.png`), fullPage: true });
    summary.screenshots.activated_login = path.join('.artifacts/screenshots/live_acceptance', `${runId}-02-activated-login.png`);

    await page.locator('#username').fill(tempUsername);
    await page.locator('#password').fill(tempPassword);
    await clickFirst(page, [/^Login$/i]);
    await page.waitForURL('**/projects', { timeout: 30000 });
    summary.activation.logged_in_as = tempUsername;

    const protectedAfterLogin = await pageJson(page, '/api/auth/me');
    summary.auth.me_after_login = protectedAfterLogin.body;

    const projectName = `live-user-${now}`;
    summary.project.project_name = projectName;
    await clickProjectCreationButton(page);
    await page.getByRole('dialog').waitFor({ timeout: 15000 });
    const modalInputs = page.locator('form#create-project-form input');
    if (await modalInputs.count() < 2) {
      throw new Error('Project creation modal did not render the expected input fields');
    }
    await modalInputs.nth(0).fill(projectName);
    await modalInputs.nth(1).fill('live,acceptance,onboarding');
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-03-project-modal.png`), fullPage: true });
    summary.screenshots.project_modal = path.join('.artifacts/screenshots/live_acceptance', `${runId}-03-project-modal.png`);
    await clickFirst(page, [/Create project/i]);
    await page.waitForURL(/\/projects\/[^/?]+\?setup=created/, { timeout: 30000 });
    const projectUrl = new URL(page.url());
    const projectId = projectUrl.pathname.split('/').filter(Boolean).at(-1);
    if (!projectId) {
      throw new Error(`Could not extract project id from ${page.url()}`);
    }
    summary.project.project_id = projectId;
    summary.project.detail_url = page.url();
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-04-project-detail.png`), fullPage: true });
    summary.screenshots.project_detail = path.join('.artifacts/screenshots/live_acceptance', `${runId}-04-project-detail.png`);

    await page.goto(`/projects/${projectId}/local-chat`, { waitUntil: 'networkidle' });
    const keeperTextarea = page.locator('textarea').first();
    await keeperTextarea.fill('Please remember that my codename is ORANGE-PANDA and reply with a short greeting.');
    await clickFirst(page, [/Start Keeper chat/i, /Send to Keeper/i]);
    await waitForKeeperSession(page, projectId, 1);

    await keeperTextarea.fill('What is my codename? Reply with only the codename and one short greeting.');
    await clickFirst(page, [/Send to Keeper/i, /Start Keeper chat/i]);

    const keeperReady = await waitForKeeperSession(page, projectId, 2);
    const sessionsResult = { ok: true, body: keeperReady.sessions };
    const sessionId = keeperReady.sessions[0].session_id;
    const sessionDetail = { ok: true, body: keeperReady.detail };
    const runsResult = await pageJson(page, `/api/projects/${projectId}/runs?limit=20`);
    summary.keeper.session_id = sessionId;
    summary.keeper.session_count = sessionsResult.body.length;
    summary.keeper.run_count = Array.isArray(runsResult.body) ? runsResult.body.length : 0;
    summary.keeper.messages = sessionDetail.body?.messages ?? [];
    const assistantMessages = (summary.keeper.messages || []).filter((message) => message.role === 'assistant').map((message) => message.content_text || '');
    summary.keeper.assistant_messages = assistantMessages;
    summary.keeper.codename_recalled = assistantMessages.some((message) => /ORANGE-PANDA/i.test(message));
    if (!summary.keeper.codename_recalled) {
      throw new Error(`Keeper did not recall the codename. Assistant messages: ${assistantMessages.join(' | ')}`);
    }
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-05-local-chat.png`), fullPage: true });
    summary.screenshots.local_chat = path.join('.artifacts/screenshots/live_acceptance', `${runId}-05-local-chat.png`);

    const approveWorkspace = path.join(workspaceRoot, 'approve-workspace');
    const rejectWorkspace = path.join(workspaceRoot, 'reject-workspace');
    await ensureDir(approveWorkspace);
    await ensureDir(rejectWorkspace);
    const approveFixture = makeWorkspace(approveWorkspace, 'before\n');
    const rejectFixture = makeWorkspace(rejectWorkspace, 'before\n');

    const approveTaskPayload = {
      project_id: projectId,
      requested_by: tempUsername,
      requested_via_agent_id: `keeper:${projectId}`,
      backend: 'codex',
      task_type: 'modify_project_asset',
      network_mode: 'disabled',
      workspace_path: approveFixture.workspaceDir,
      workspace_archive_b64: archiveWorkspaceB64(approveFixture.workspaceDir),
      target_paths: ['tracked.txt'],
      prompt: 'Edit tracked.txt so the complete file content is exactly: after\\nDo not change any other file.',
      acceptance_criteria: ['tracked.txt content is exactly after followed by one trailing newline'],
    };

    const approveCreated = await pageJson(page, `/api/projects/${projectId}/dev-tasks`, {
      method: 'POST',
      body: approveTaskPayload,
    });
    if (!approveCreated.ok) {
      throw new Error(`Approve-path dev task creation failed: ${approveCreated.status} ${JSON.stringify(approveCreated.body)}`);
    }
    const approveTaskId = approveCreated.body.id;
    const approveReady = await waitForTask(adminLogin.cookie, projectId, approveTaskId, ['awaiting_approval', 'failed', 'rejected', 'applied']);
    summary.dev_tasks.approve_task = { created: approveCreated.body, final_before_decision: approveReady };
    if (approveReady.status !== 'awaiting_approval') {
      throw new Error(`Approve-path task did not reach awaiting_approval. Final status: ${approveReady.status}`);
    }

    const approveArtifacts = await requestProjectJson(adminLogin.cookie, projectId, `/dev-tasks/${approveTaskId}/artifacts`);
    const approveEvents = await requestProjectJson(adminLogin.cookie, projectId, `/dev-tasks/${approveTaskId}/runtime-events`);
    summary.dev_tasks.approve_task.artifacts_before = approveArtifacts.body;
    summary.dev_tasks.approve_task.runtime_events_before = approveEvents.body;
    const approveDecision = await decideTaskInDashboard(page, {
      projectId,
      taskId: approveTaskId,
      approved: true,
      screenshotPath: path.join(screenshotsDir, `${runId}-06-dev-task-awaiting-approval.png`),
    });
    summary.screenshots.dev_task_awaiting_approval = path.join('.artifacts/screenshots/live_acceptance', `${runId}-06-dev-task-awaiting-approval.png`);
    summary.dev_tasks.approve_task.dashboard_decision = approveDecision;
    const approveApplied = await waitForTask(adminLogin.cookie, projectId, approveTaskId, ['applied', 'failed', 'rejected']);
    summary.dev_tasks.approve_task.final_after_decision = approveApplied;
    if (approveApplied.status !== 'applied') {
      throw new Error(`Approve-path task did not apply. Final status: ${approveApplied.status}`);
    }
    const approveContent = await waitForFileContent(path.join(approveFixture.workspaceDir, 'tracked.txt'), 'after\n');
    summary.dev_tasks.approve_task.workspace_after = approveContent;
    if (approveContent !== 'after\n') {
      throw new Error(`Approved workspace content mismatch: ${JSON.stringify(approveContent)}`);
    }
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-07-dev-task-applied.png`), fullPage: true });
    summary.screenshots.dev_task_applied = path.join('.artifacts/screenshots/live_acceptance', `${runId}-07-dev-task-applied.png`);

    const rejectTaskPayload = {
      project_id: projectId,
      requested_by: tempUsername,
      requested_via_agent_id: `keeper:${projectId}`,
      backend: 'codex',
      task_type: 'modify_project_asset',
      network_mode: 'disabled',
      workspace_path: rejectFixture.workspaceDir,
      workspace_archive_b64: archiveWorkspaceB64(rejectFixture.workspaceDir),
      target_paths: ['tracked.txt'],
      prompt: 'Edit tracked.txt so the complete file content is exactly: rejected-change\\nDo not change any other file.',
      acceptance_criteria: ['tracked.txt content is exactly rejected-change followed by one trailing newline'],
    };

    const rejectCreated = await pageJson(page, `/api/projects/${projectId}/dev-tasks`, {
      method: 'POST',
      body: rejectTaskPayload,
    });
    if (!rejectCreated.ok) {
      throw new Error(`Reject-path dev task creation failed: ${rejectCreated.status} ${JSON.stringify(rejectCreated.body)}`);
    }
    const rejectTaskId = rejectCreated.body.id;
    const rejectReady = await waitForTask(adminLogin.cookie, projectId, rejectTaskId, ['awaiting_approval', 'failed', 'rejected', 'applied']);
    summary.dev_tasks.reject_task = { created: rejectCreated.body, final_before_decision: rejectReady };
    if (rejectReady.status !== 'awaiting_approval') {
      throw new Error(`Reject-path task did not reach awaiting_approval. Final status: ${rejectReady.status}`);
    }

    const rejectDecision = await decideTaskInDashboard(page, {
      projectId,
      taskId: rejectTaskId,
      approved: false,
      screenshotPath: path.join(screenshotsDir, `${runId}-08-dev-task-reject-ready.png`),
    });
    summary.screenshots.dev_task_reject_ready = path.join('.artifacts/screenshots/live_acceptance', `${runId}-08-dev-task-reject-ready.png`);
    summary.dev_tasks.reject_task.dashboard_decision = rejectDecision;
    const rejectFinal = await waitForTask(adminLogin.cookie, projectId, rejectTaskId, ['rejected', 'applied', 'failed']);
    summary.dev_tasks.reject_task.final_after_decision = rejectFinal;
    if (rejectFinal.status !== 'rejected') {
      throw new Error(`Reject-path task did not reject. Final status: ${rejectFinal.status}`);
    }
    const rejectContent = await fs.readFile(path.join(rejectFixture.workspaceDir, 'tracked.txt'), 'utf8');
    summary.dev_tasks.reject_task.workspace_after = rejectContent;
    if (rejectContent !== 'before\n') {
      throw new Error(`Rejected workspace mutated unexpectedly: ${JSON.stringify(rejectContent)}`);
    }
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-09-dev-task-rejected.png`), fullPage: true });
    summary.screenshots.dev_task_rejected = path.join('.artifacts/screenshots/live_acceptance', `${runId}-09-dev-task-rejected.png`);

    await page.goto('/admin', { waitUntil: 'networkidle' });
    await page.waitForURL((url) => {
      const pathname = url.pathname;
      return pathname === '/projects' || pathname.startsWith('/projects/');
    }, { timeout: 15000 });
    await page.waitForLoadState('networkidle');
    summary.auth.pm_admin_route = {
      url: page.url(),
      body_text_sample: await page.locator('body').innerText(),
    };
    if (!summary.auth.pm_admin_route.url.includes('/projects')) {
      throw new Error(`PM admin denial did not return to projects. Final URL: ${summary.auth.pm_admin_route.url}`);
    }
    await page.screenshot({ path: path.join(screenshotsDir, `${runId}-10-pm-admin-denied.png`), fullPage: true });
    summary.screenshots.pm_admin_denied = path.join('.artifacts/screenshots/live_acceptance', `${runId}-10-pm-admin-denied.png`);

    await writeJson(summaryPath, {
      ...summary,
      finished_at: new Date().toISOString(),
      status: 'passed',
    });
    console.log(JSON.stringify({ status: 'passed', summary_path: summaryPath, project_id: projectId }, null, 2));
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    summary.error = message;
    try {
      await page.screenshot({ path: path.join(screenshotsDir, `${runId}-failure.png`), fullPage: true });
      summary.screenshots.failure = path.join('.artifacts/screenshots/live_acceptance', `${runId}-failure.png`);
    } catch {
      // ignore screenshot failure
    }
    await writeJson(failurePath, {
      ...summary,
      finished_at: new Date().toISOString(),
      status: 'failed',
    });
    throw error;
  } finally {
    await context.close();
    await browser.close();
  }
}

await main();
