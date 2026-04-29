import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  DetailFactGrid,
  ExtensionCatalogCard,
  ExtensionCatalogRow,
  ExtensionSection,
  SourceObservabilityList,
} from "./extension-hub";
import { DashboardLanguageProvider } from "@/lib/dashboard-language-provider";
import type { ExtensionHubEntry } from "@/lib/extensions-hub";
import type { MarketplaceSourceRecord } from "@/types/api";

const entry: ExtensionHubEntry = {
  catalog: {
    extension_id: "publisher.analytics_bundle",
    extension_type: "bundle",
    version: "1.2.3",
    publisher: "OpenHive",
    display_name: "Analytics Bundle",
    description: "Shared analytics automation for operator review.",
    source_type: "built_in",
    source_id: "built-in",
    trust_tier: "first_party",
    review_status: "approved",
    runtime: "builtin",
    supported_channel_providers: ["feishu"],
    capabilities_provided: ["reporting"],
    capabilities_required: ["storage"],
    install_ref: "builtin://analytics",
    docs_url: "https://example.com/docs",
  },
  installed: {
    extension_id: "publisher.analytics_bundle",
    version: "1.2.3",
    installed_from_source_id: "built-in",
    installed_from_source_type: "built_in",
    install_state: "installed",
    enabled: true,
    installed_at: "2026-04-10T09:00:00Z",
    installed_by: "admin",
    local_runtime_ref: null,
    error: null,
  },
};

const source: MarketplaceSourceRecord = {
  source_id: "built-in",
  source_type: "built_in",
  display_name: "Built in catalog",
  base_url: null,
  enabled: true,
  priority: 1,
  requires_auth: false,
  last_sync_at: "2026-04-10T09:00:00Z",
  last_sync_status: "ok",
};

describe("ExtensionCatalogCard", () => {
  it("renders dashboard-style actions and invokes the toggle handler", async () => {
    const onToggleEnabled = vi.fn();

    render(
      <ExtensionCatalogCard
        entry={entry}
        detailHref="/extensions/publisher.analytics_bundle"
        installPending={false}
        togglePending={false}
        onInstall={vi.fn()}
        onToggleEnabled={onToggleEnabled}
      />,
    );

    expect(screen.getByRole("link", { name: "View details" })).toHaveClass("rounded-full");
    expect(screen.getByText("Installed and enabled")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Disable" })).toHaveClass("text-amber-900");
    expect(screen.getByRole("button", { name: "Disable" })).not.toHaveClass("text-white");

    await userEvent.click(screen.getByRole("button", { name: "Disable" }));
    expect(onToggleEnabled).toHaveBeenCalledTimes(1);
  });

  it("renders localized action labels when the dashboard language is Chinese", () => {
    window.localStorage.setItem("openhive.dashboard.language", "zh-CN");
    render(
      <DashboardLanguageProvider
        initialResolvedLanguage={{ preference: "zh-CN", effective: "zh-CN", source: "explicit" }}
      >
        <ExtensionCatalogCard
          entry={entry}
          detailHref="/extensions/publisher.analytics_bundle"
          installPending={false}
          togglePending={false}
          onInstall={vi.fn()}
          onToggleEnabled={vi.fn()}
        />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByRole("link", { name: "查看详情" })).toBeInTheDocument();
    expect(screen.getByText("已安装并启用")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "停用" })).toBeInTheDocument();
    window.localStorage.removeItem("openhive.dashboard.language");
  });
});

describe("ExtensionCatalogRow", () => {
  it("renders a scannable catalog row with the same actions", async () => {
    const onToggleEnabled = vi.fn();

    render(
      <ExtensionCatalogRow
        entry={entry}
        detailHref="/extensions/publisher.analytics_bundle"
        installPending={false}
        togglePending={false}
        onInstall={vi.fn()}
        onToggleEnabled={onToggleEnabled}
      />,
    );

    expect(screen.getByRole("heading", { name: "Analytics Bundle" })).toBeInTheDocument();
    expect(screen.getByText("publisher.analytics_bundle")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View details" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Disable" }));
    expect(onToggleEnabled).toHaveBeenCalledTimes(1);
  });
});

describe("DetailFactGrid", () => {
  it("wraps mono values inside muted dashboard cards", () => {
    render(
      <DetailFactGrid
        facts={[
          { label: "Install ref", value: "builtin://analytics/very-long-runtime-reference", mono: true },
        ]}
      />,
    );

    const value = screen.getByText("builtin://analytics/very-long-runtime-reference");
    expect(value).toHaveClass("break-all");
    expect(value).toHaveClass("font-mono");
  });
});

describe("ExtensionSection", () => {
  it("passes through anchor ids for in-page console navigation", () => {
    render(
      <ExtensionSection id="install-state" title="Install state">
        <div>Body</div>
      </ExtensionSection>,
    );

    expect(document.getElementById("install-state")).toBeInTheDocument();
    expect(screen.getByText("Install state")).toBeInTheDocument();
  });
});

describe("SourceObservabilityList", () => {
  it("renders source rows with shared status badges", () => {
    render(<SourceObservabilityList sources={[source]} emptyText="No sources" />);

    expect(screen.getByText("Built in catalog")).toBeInTheDocument();
    expect(screen.getByText("Synced successfully")).toBeInTheDocument();
    expect(screen.getByText("No auth required")).toBeInTheDocument();
  });

  it("renders localized source observability copy", () => {
    window.localStorage.setItem("openhive.dashboard.language", "zh-CN");
    render(
      <DashboardLanguageProvider
        initialResolvedLanguage={{ preference: "zh-CN", effective: "zh-CN", source: "explicit" }}
      >
        <SourceObservabilityList sources={[source]} emptyText="无来源" />
      </DashboardLanguageProvider>,
    );

    expect(screen.getByText("同步成功")).toBeInTheDocument();
    expect(screen.getByText("无需认证")).toBeInTheDocument();
    window.localStorage.removeItem("openhive.dashboard.language");
  });
});
