import { afterEach, describe, expect, it, vi } from "vitest";

import { adminApi, channelsApi, extensionsApi, projectsApi, scoutsApi, type ApiError } from "@/lib/api";
import type { RuntimeApprovalResumeRequest } from "@/types/api";
import { getE2eMocks } from "@/lib/e2e-mocks";

describe("typed DELETE facade calls", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    if (typeof window !== "undefined") {
      delete window.__OPENHIVE_E2E_MOCKS__;
    }
    document.cookie = "session_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("handles 204 delete responses for channels", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 204,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(channelsApi.delete("proj-001", "chan-123")).resolves.toBeUndefined();
    expect(fetchMock).toHaveBeenCalledWith("/api/projects/proj-001/channels/chan-123", {
      method: "DELETE",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });

  it("encodes scout identifiers in typed delete paths", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 204,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(scoutsApi.delete("proj-001", "oc_group/1")).resolves.toBeUndefined();
    expect(fetchMock).toHaveBeenCalledWith("/api/projects/proj-001/scouts/oc_group%2F1", {
      method: "DELETE",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });

  it("posts write-only provider secret updates through the admin API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          provider_id: "qwen",
          adapter_type: "openai_compatible",
          display_name: "Qwen",
          secret_binding_mode: "gateway_managed",
          secret_binding_status: "configured",
          models: [],
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.setAiProviderSecret("qwen", { secret: "new-secret-value" });
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/ai/providers/qwen/secret", {
      method: "PUT",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ secret: "new-secret-value" }),
    });
  });

  it("deletes stored provider secrets through the admin API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          provider_id: "qwen",
          adapter_type: "openai_compatible",
          display_name: "Qwen",
          secret_binding_mode: "env",
          secret_binding_status: "bound",
          models: [],
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.clearAiProviderSecret("qwen");
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/ai/providers/qwen/secret", {
      method: "DELETE",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });

  it("lists orphaned runtime projects through the admin API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify([
          {
            project_id: "bg08_local_proof_1776476801",
            project_name: "BG08 Local Proof 1776476801",
            pm_user_id: "admin",
            config_path: "projects/bg08_local_proof_1776476801/config.yaml",
            created_at: "2026-04-18T08:10:00Z",
          },
        ]),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.listOrphanedProjects();
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/platform/orphaned-projects", {
      method: "GET",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });

  it("posts orphaned runtime project archives through the admin API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          archived_projects: [
            {
              project_id: "bg08_local_proof_1776476801",
              project_name: "BG08 Local Proof 1776476801",
            },
          ],
          skipped_projects: [],
          archived_project_ids: ["bg08_local_proof_1776476801"],
          skipped_project_ids: [],
          audit_change_id: "77",
          audit_agent_id: "gateway:admin-orphaned-projects",
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.archiveOrphanedProjects({ project_ids: ["bg08_local_proof_1776476801"] });
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/platform/orphaned-projects/archive", {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ project_ids: ["bg08_local_proof_1776476801"] }),
    });
  });

  it("supports explicit project lifecycle discovery filters through the projects API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: {
          "Content-Type": "application/json",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await projectsApi.list({ statuses: ["active", "archived"] });
    expect(fetchMock).toHaveBeenCalledWith("/api/projects?status=active&status=archived", {
      method: "GET",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
    });
  });

  it("posts runtime approval resume decisions through the projects API facade", async () => {
    const response = {
      project_id: "proj-001",
      run_id: "run-123",
      agent_id: "keeper:proj-001",
      status: "resumed",
      reply: "The run continued.",
      message: "The run continued.",
    };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(response), {
        status: 200,
        headers: {
          "Content-Type": "application/json",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const request: RuntimeApprovalResumeRequest = {
      approval_request_id: "approval-123",
      tool_use_id: "toolu-123",
      status: "approved",
      reason: "Approved by PM",
    };

    await expect(projectsApi.resumeRunApproval("proj-001", "run-123", request)).resolves.toEqual(response);
    expect(fetchMock).toHaveBeenCalledWith("/api/projects/proj-001/runs/run-123/approval-resume", {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
    });
  });

  it("surfaces structured archived lifecycle errors with the backend message", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "project_archived_read_only",
            message: "Project 'proj-001' is archived and read-only. Channel creation is unavailable.",
            project_id: "proj-001",
            project_status: "archived",
          },
        }),
        {
          status: 409,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(channelsApi.create("proj-001", {
      feishu_app_id: "cli_app",
      app_secret: "secret",
      label: "Bot",
    })).rejects.toMatchObject({
      name: "ApiError",
      status: 409,
      message: "Project 'proj-001' is archived and read-only. Channel creation is unavailable.",
      detail: {
        code: "project_archived_read_only",
        project_id: "proj-001",
        project_status: "archived",
      },
    } satisfies Partial<ApiError>);
  });

  it("patches platform user lifecycle status through the admin API facade", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          user: {
            username: "pm-disabled",
            role: "pm",
            status: "active",
            activation_expires_at: null,
            status_changed_at: "2026-04-27T09:00:00Z",
            status_changed_by: "admin",
            feishu_user_id: null,
            invited_by: "admin",
            created_at: "2026-04-10T09:00:00Z",
          },
          activation_url: null,
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.updateUserStatus("pm-disabled", { status: "active" });
    expect(fetchMock).toHaveBeenCalledWith("/api/admin/users/pm-disabled/status", {
      method: "PATCH",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ status: "active" }),
    });
  });

  it("assigns starter extension skills to a scout in e2e mock mode", async () => {
    document.cookie = "session_token=mock-session-token; path=/";
    const baselineMocks = getE2eMocks();
    if (!baselineMocks) {
      throw new Error("Expected baseline E2E mocks for the mock session cookie");
    }
    window.__OPENHIVE_E2E_MOCKS__ = structuredClone(baselineMocks);
    document.cookie = "session_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";

    await expect(extensionsApi.assign({
      project_id: "proj-001",
      extension_id: "skill_pack.document.reader",
      version: "0.9.0",
      assignment_type: "agent",
      agent_id: "scout:proj-001:grp1",
    })).resolves.toEqual(expect.objectContaining({
      project_id: "proj-001",
      extension_id: "skill_pack.document.reader",
      assignment_type: "agent",
      agent_id: "scout:proj-001:grp1",
    }));

    const scout = window.__OPENHIVE_E2E_MOCKS__?.mockProjectDetail.scouts[0];
    expect(scout?.extension_assignments).toEqual([
      expect.objectContaining({
        extension_id: "skill_pack.document.reader",
        version: "0.9.0",
        assignment_type: "agent",
        agent_id: "scout:proj-001:grp1",
      }),
    ]);
    expect(scout?.installed_skill_assignments).toEqual(expect.arrayContaining([
      expect.objectContaining({
        name: "document-reader-pdf",
        managed_by_extensions: ["skill_pack.document.reader"],
      }),
      expect.objectContaining({
        name: "document-reader-docx",
        managed_by_extensions: ["skill_pack.document.reader"],
      }),
      expect.objectContaining({
        name: "document-reader-xlsx",
        managed_by_extensions: ["skill_pack.document.reader"],
      }),
    ]));
  });
});
