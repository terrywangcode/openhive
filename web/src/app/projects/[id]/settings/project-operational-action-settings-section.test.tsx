import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import { ProjectOperationalActionSettingsSection } from "./project-operational-action-settings-section";

const { projectsApi, useAuth } = vi.hoisted(() => ({
  useAuth: vi.fn(() => ({ user: { role: "admin" } })),
  projectsApi: {
    getOperationalActionSettings: vi.fn(async () => ({
      packs: [
        {
          pack_id: "customer_signal_triage",
          display_name: "Customer Signal Triage",
          enabled: true,
          installed: true,
          source: "builtin",
          version: "1.0.0",
          rule_count: 5,
          sample_signal_count: 1,
        },
        {
          pack_id: "policy_monitor",
          display_name: "Policy Monitor",
          enabled: false,
          installed: false,
          source: "builtin",
          version: "1.0.0",
          rule_count: 4,
          sample_signal_count: 1,
        },
      ],
      policy: {
        approval_required: true,
        required_role: "pm" as const,
        connector_mode: "local_record_only" as "local_record_only" | "target_binding",
        external_writeback_enabled: false,
      },
      boundary_notes: [
        "The current connector mode is local_record_only; no external CRM, ticketing, chat, or policy system writeback is enabled.",
      ],
    })),
    updateOperationalActionSettings: vi.fn(async (_projectId: string, request: object) => ({
      packs: [],
      policy: {
        approval_required: true,
        required_role: "admin" as const,
        connector_mode: "local_record_only" as "local_record_only" | "target_binding",
        external_writeback_enabled: false,
      },
      boundary_notes: [],
      request,
    })),
  },
}));

vi.mock("@/lib/api", () => ({ projectsApi }));
vi.mock("@/lib/auth-context", () => ({ useAuth }));

describe("ProjectOperationalActionSettingsSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("lets admins enable packs and save approval ownership without external writeback", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProjectOperationalActionSettingsSection projectId="proj-123" />);

    expect(await screen.findByText("Customer Signal Triage")).toBeInTheDocument();
    expect(screen.getByText("Policy Monitor")).toBeInTheDocument();
    expect(screen.getByText(/no external CRM/)).toBeInTheDocument();
    expect(screen.getByText("Local record only")).toBeInTheDocument();
    expect(screen.getByText("External writeback disabled")).toBeInTheDocument();
    expect(screen.getByText("Installed · builtin · 1.0.0")).toBeInTheDocument();
    expect(screen.getByText("Catalog · builtin · 1.0.0")).toBeInTheDocument();

    await user.click(screen.getByLabelText(/Policy Monitor/));
    await user.selectOptions(screen.getByRole("combobox"), "admin");
    await user.click(screen.getByRole("button", { name: "Save operational settings" }));

    await waitFor(() => {
      expect(projectsApi.updateOperationalActionSettings).toHaveBeenCalledWith("proj-123", {
        enabled_pack_ids: ["customer_signal_triage", "policy_monitor"],
        approval_required: true,
        required_role: "admin",
      });
    });
  });

  it("shows target-binding connector mode and proof boundary copy", async () => {
    projectsApi.getOperationalActionSettings.mockResolvedValueOnce({
      packs: [
        {
          pack_id: "intelligence_briefing",
          display_name: "Intelligence Briefing",
          enabled: true,
          installed: true,
          source: "project-local",
          version: "2026.05.07",
          rule_count: 3,
          sample_signal_count: 1,
        },
      ],
      policy: {
        approval_required: true,
        required_role: "pm" as const,
        connector_mode: "target_binding" as const,
        external_writeback_enabled: true,
      },
      boundary_notes: [
        "Approved actions can execute only through enabled project-scoped connector target bindings.",
        "External writeback still requires a named fixture/sandbox/tenant proof level before broad claims.",
      ],
    });

    renderWithProviders(<ProjectOperationalActionSettingsSection projectId="proj-123" />);

    expect(await screen.findByText("Intelligence Briefing")).toBeInTheDocument();
    expect(screen.getByText("Target binding")).toBeInTheDocument();
    expect(screen.getByText("External writeback enabled")).toBeInTheDocument();
    expect(screen.getByText("Installed · project-local · 2026.05.07")).toBeInTheDocument();
    expect(screen.getByText(/fixture\/sandbox\/tenant proof level/)).toBeInTheDocument();
  });
});

function renderWithProviders(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <DashboardLanguageProvider>{ui}</DashboardLanguageProvider>
    </QueryClientProvider>,
  );
}
