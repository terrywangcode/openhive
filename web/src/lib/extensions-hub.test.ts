import { describe, expect, it } from "vitest";
import type {
  ExtensionCatalogRecord,
  InstalledExtensionRecord,
} from "@/types/api";
import {
  buildExtensionHubEntries,
  createInstalledExtensionRecord,
  describeInstallStatus,
  filterExtensionCatalog,
  findExtensionHubEntry,
  upsertInstalledExtension,
} from "@/lib/extensions-hub";

const catalog: ExtensionCatalogRecord[] = [
  {
    extension_id: "bundle.gamma",
    extension_type: "bundle",
    version: "2.3.0",
    publisher: "openhive-private",
    display_name: "Bundle Gamma",
    description: "Private bundle for operator playbooks.",
    source_type: "private_registry",
    source_id: "private",
    trust_tier: "private_signed",
    review_status: "approved",
    runtime: "sandboxed_package",
    supported_channel_providers: ["wechat"],
    capabilities_provided: ["reports.generate"],
    capabilities_required: ["workspace.read"],
    install_ref: "/mock/extensions/private/bundle-gamma/extension.yaml",
    docs_url: "/mock/extensions/private/bundle-gamma/README.md",
  },
  {
    extension_id: "plugin.alpha",
    extension_type: "plugin",
    version: "1.0.0",
    publisher: "openhive",
    display_name: "Plugin Alpha",
    description: "Built-in extension for marketplace previews.",
    source_type: "built_in",
    source_id: "builtin",
    trust_tier: "first_party",
    review_status: "first_party",
    runtime: "builtin",
    supported_channel_providers: ["feishu"],
    capabilities_provided: [],
    capabilities_required: [],
    install_ref: "/mock/extensions/builtin/plugin-alpha/extension.yaml",
    docs_url: "/mock/extensions/builtin/plugin-alpha/README.md",
  },
  {
    extension_id: "plugin.beta",
    extension_type: "plugin",
    version: "1.0.0",
    publisher: "openhive-community",
    display_name: "Plugin Beta",
    description: "Uploaded extension used by Extension Hub mocks.",
    source_type: "local_upload",
    source_id: "uploaded",
    trust_tier: "verified_public",
    review_status: "verified",
    runtime: "builtin",
    supported_channel_providers: ["feishu"],
    capabilities_provided: [],
    capabilities_required: [],
    install_ref: "/mock/extensions/uploaded/plugin-beta/extension.yaml",
    docs_url: null,
  },
];

const installed: InstalledExtensionRecord[] = [
  {
    extension_id: "plugin.alpha",
    version: "1.0.0",
    installed_from_source_id: "builtin",
    installed_from_source_type: "built_in",
    install_state: "installed",
    enabled: true,
    installed_at: "2025-06-01T08:00:00Z",
    installed_by: "admin",
    local_runtime_ref: "/mock/extensions/builtin/plugin-alpha/extension.yaml",
    error: null,
  },
];

describe("extensions hub helpers", () => {
  it("merges catalog entries with installed state and sorts installed items first", () => {
    const entries = buildExtensionHubEntries(catalog, installed);

    expect(entries.map((entry) => entry.catalog.extension_id)).toEqual([
      "plugin.alpha",
      "bundle.gamma",
      "plugin.beta",
    ]);
    expect(entries[0]?.installed?.enabled).toBe(true);
    expect(entries[1]?.installed).toBeNull();
  });

  it("filters by source, trust, install state, and text query", () => {
    expect(
      filterExtensionCatalog(catalog, installed, {
        sourceType: "local_upload",
      }).map((item) => item.extension_id),
    ).toEqual(["plugin.beta"]);

    expect(
      filterExtensionCatalog(catalog, installed, {
        trustTier: "private_signed",
      }).map((item) => item.extension_id),
    ).toEqual(["bundle.gamma"]);

    expect(
      filterExtensionCatalog(catalog, installed, {
        installed: true,
      }).map((item) => item.extension_id),
    ).toEqual(["plugin.alpha"]);

    expect(
      filterExtensionCatalog(catalog, installed, {
        q: "community",
      }).map((item) => item.extension_id),
    ).toEqual(["plugin.beta"]);
  });

  it("creates and upserts installed records for newly installed catalog entries", () => {
    const nextRecord = createInstalledExtensionRecord(catalog, installed, {
      source_id: "uploaded",
      extension_id: "plugin.beta",
      version: "1.0.0",
    }, "admin");

    expect(nextRecord.enabled).toBe(false);
    expect(nextRecord.installed_from_source_type).toBe("local_upload");

    const merged = upsertInstalledExtension(installed, nextRecord);
    expect(merged.map((item) => item.extension_id)).toEqual(["plugin.alpha", "plugin.beta"]);
  });

  it("finds a detail entry and reports install status text", () => {
    const installedEntry = findExtensionHubEntry(catalog, installed, "plugin.alpha");
    const notInstalledEntry = findExtensionHubEntry(catalog, installed, "bundle.gamma");

    expect(installedEntry?.catalog.display_name).toBe("Plugin Alpha");
    expect(describeInstallStatus(installedEntry!)).toBe("Installed and enabled");
    expect(describeInstallStatus(notInstalledEntry!)).toBe("Available to install");
    expect(findExtensionHubEntry(catalog, installed, "missing.extension")).toBeNull();
  });
});
