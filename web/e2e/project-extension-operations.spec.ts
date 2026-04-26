import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test.describe("Project extension operations", () => {
  test("shows an authorization-aware empty state for PM users", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockUser: {
          username: "pm-user",
          role: "pm",
          projects: ["proj-001"],
        },
        mockProjectDetail: {
          project_id: "proj-001",
          project_name: "Project Atlas",
          status: "active",
          pm_user_id: "pm-user",
          created_at: "2025-01-01T00:00:00Z",
          keeper_installed_skills: [],
          keeper_skill_assignments: [],
          keeper_extension_assignments: [],
          agents: [
            {
              agent_id: "keeper:proj-001",
              agent_type: "keeper",
              status: "active",
              last_active: "2025-06-01T12:00:00Z",
              error_message: null,
            },
          ],
          scouts: [
            {
              agent_id: "scout:proj-001:grp1",
              group_id: "oc_grp1",
              group_name: "Customer Group A",
              group_type: "client",
              status: "active",
              installed_skills: [],
              installed_skill_assignments: [],
              extension_assignments: [],
              channel_id: "ch-001",
              role_description: "Track project signals in the group.",
              created_at: "2025-01-15T00:00:00Z",
            },
          ],
          recent_changes: [],
        },
        mockProjectExtensionAuthorizations: [],
      },
    });

    await page.goto("/projects/proj-001/settings");

    const extensionSection = page.locator("#project-extension-operations");
    await expect(extensionSection.getByRole("heading", { name: "Project extensions" })).toBeVisible({ timeout: 10000 });
    await expect(extensionSection.getByText("No extensions are authorized for this project yet.")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("heading", { name: "Skill governance" })).toHaveCount(0);
  });

  test("lets a PM assign an authorized extension and edit the project-local copy from extension context", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockUser: {
          username: "pm-user",
          role: "pm",
          projects: ["proj-001"],
        },
        mockProjectDetail: {
          project_id: "proj-001",
          project_name: "Project Atlas",
          status: "active",
          pm_user_id: "pm-user",
          created_at: "2025-01-01T00:00:00Z",
          keeper_installed_skills: [],
          keeper_skill_assignments: [],
          keeper_extension_assignments: [],
          agents: [
            {
              agent_id: "keeper:proj-001",
              agent_type: "keeper",
              status: "active",
              last_active: "2025-06-01T12:00:00Z",
              error_message: null,
            },
          ],
          scouts: [
            {
              agent_id: "scout:proj-001:grp1",
              group_id: "oc_grp1",
              group_name: "Customer Group A",
              group_type: "client",
              status: "active",
              installed_skills: [],
              installed_skill_assignments: [],
              extension_assignments: [],
              channel_id: "ch-001",
              role_description: "Track document questions in the group.",
              created_at: "2025-01-15T00:00:00Z",
            },
          ],
          recent_changes: [],
        },
        mockInstalledExtensions: [
          {
            extension_id: "skill_pack.document.reader",
            version: "0.9.0",
            installed_from_source_id: "builtin",
            installed_from_source_type: "built_in",
            install_state: "installed",
            enabled: true,
            installed_at: "2025-06-01T08:00:00Z",
            installed_by: "admin",
            local_runtime_ref: null,
            error: null,
          },
        ],
        mockProjectExtensionAuthorizations: [
          {
            project_id: "proj-001",
            extension_id: "skill_pack.document.reader",
            operator_user_id: null,
            rights: {
              can_assign: true,
              can_edit_local_copy: true,
              can_pin_version: true,
              can_upgrade_version: true,
              can_override_source: false,
              can_promote_shared: false,
            },
            created_at: "2025-06-01T08:00:00Z",
            updated_at: "2025-06-01T08:00:00Z",
            updated_by: "admin",
          },
        ],
      },
    });

    await page.goto("/projects/proj-001/settings");

    const extensionSection = page.locator("#project-extension-operations");
    await expect(extensionSection.getByRole("heading", { name: "Project extensions" })).toBeVisible({ timeout: 10000 });

    await page.getByLabel("Target agent").selectOption({ label: "Customer Group A (oc_grp1)" });
    await page.getByRole("button", { name: "Assign to target" }).click();

    await expect(extensionSection.getByText("Extension assigned to the selected target.")).toBeVisible({ timeout: 10000 });
    await expect(extensionSection.getByRole("heading", { name: "Project-local copies" })).toBeVisible({ timeout: 10000 });

    await extensionSection.getByRole("button", { name: "Edit local copy" }).first().click();
    await page.getByLabel("scripts/run.py").fill('print("pm customized extension copy")');
    await page.getByRole("button", { name: "Save local copy" }).click();

    await expect(extensionSection.getByText("Project-local copy saved.")).toBeVisible({ timeout: 10000 });
    await expect(extensionSection.getByText("Local copy changed")).toBeVisible({ timeout: 10000 });
  });

  test("lets a PM update an assigned extension target to the installed version", async ({ page }) => {
    await loginAs(page, {
      overrides: {
        mockUser: {
          username: "pm-user",
          role: "pm",
          projects: ["proj-001"],
        },
        mockProjectDetail: {
          project_id: "proj-001",
          project_name: "Project Atlas",
          status: "active",
          pm_user_id: "pm-user",
          created_at: "2025-01-01T00:00:00Z",
          keeper_installed_skills: [],
          keeper_skill_assignments: [],
          keeper_extension_assignments: [],
          agents: [
            {
              agent_id: "keeper:proj-001",
              agent_type: "keeper",
              status: "active",
              last_active: "2025-06-01T12:00:00Z",
              error_message: null,
            },
          ],
          scouts: [
            {
              agent_id: "scout:proj-001:grp1",
              group_id: "oc_grp1",
              group_name: "Customer Group A",
              group_type: "client",
              status: "active",
              installed_skills: ["document-reader-pdf"],
              installed_skill_assignments: [
                {
                  name: "document-reader-pdf",
                  template_name: "document-reader-pdf",
                  version: "0.9.0",
                  source: "builtin",
                  local_path: "agents/scout__proj-001__oc_grp1/skills/document-reader-pdf",
                  local_state: "clean",
                  install_mode: "catalog",
                  managed_by_extensions: ["skill_pack.document.reader"],
                },
              ],
              extension_assignments: [
                {
                  project_id: "proj-001",
                  extension_id: "skill_pack.document.reader",
                  version: "0.9.0",
                  assignment_type: "agent",
                  agent_id: "scout:proj-001:grp1",
                  enabled: true,
                  assigned_at: "2025-06-01T08:30:00Z",
                  assigned_by: "pm-user",
                },
              ],
              channel_id: "ch-001",
              role_description: "Track document questions in the group.",
              created_at: "2025-01-15T00:00:00Z",
            },
          ],
          recent_changes: [],
        },
        mockInstalledExtensions: [
          {
            extension_id: "skill_pack.document.reader",
            version: "1.2.0",
            installed_from_source_id: "builtin",
            installed_from_source_type: "built_in",
            install_state: "installed",
            enabled: true,
            installed_at: "2025-06-01T08:00:00Z",
            installed_by: "admin",
            local_runtime_ref: null,
            error: null,
          },
        ],
        mockProjectExtensionAuthorizations: [
          {
            project_id: "proj-001",
            extension_id: "skill_pack.document.reader",
            operator_user_id: null,
            rights: {
              can_assign: true,
              can_edit_local_copy: true,
              can_pin_version: true,
              can_upgrade_version: true,
              can_override_source: false,
              can_promote_shared: false,
            },
            created_at: "2025-06-01T08:00:00Z",
            updated_at: "2025-06-01T08:00:00Z",
            updated_by: "admin",
          },
        ],
      },
    });

    await page.goto("/projects/proj-001/settings");

    const extensionSection = page.locator("#project-extension-operations");
    await page.getByLabel("Target agent").selectOption({ label: "Customer Group A (oc_grp1)" });
    await expect(extensionSection.getByText("Assigned 0.9.0")).toBeVisible({ timeout: 10000 });
    await expect(extensionSection.getByText("Installed 1.2.0")).toBeVisible({ timeout: 10000 });

    await extensionSection.getByRole("button", { name: "Update to installed version" }).click();

    await expect(extensionSection.getByText("Extension version updated for the selected target.")).toBeVisible({ timeout: 10000 });
    await expect(extensionSection.getByText("Assigned 1.2.0")).toBeVisible({ timeout: 10000 });
  });
});
