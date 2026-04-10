"""Tests for local extension loading and validation."""

from __future__ import annotations

import json
from pathlib import Path

from hive.extensions import ExtensionLoader, ExtensionSource


def _write_manifest(
    root: Path,
    relative_dir: str,
    payload: dict[str, object],
    *,
    filename: str = "extension.yaml",
) -> Path:
    directory = root / relative_dir
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    if path.suffix == ".json":
        path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
    else:
        import yaml

        path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def _extension_payload(*, extension_type: str, extension_id: str) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": extension_type,
            "version": "1.0.0",
            "publisher": "openhive",
            "display_name": extension_id,
            "description": "Example manifest used in loader tests.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "first_party",
            "capabilities_provided": [],
            "capabilities_required": [],
            "recipe_ids": [],
            "supported_channel_providers": [],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [],
        }
    }


def test_loader_loads_builtin_and_private_example_extensions(tmp_path: Path) -> None:
    builtin_root = tmp_path / "builtin"
    private_root = tmp_path / "private"

    _write_manifest(
        builtin_root,
        "plugin-feishu",
        _extension_payload(
            extension_type="plugin",
            extension_id="plugin.feishu.delivery",
        ),
    )
    _write_manifest(
        private_root,
        "skill-pack",
        {
            **_extension_payload(
                extension_type="skill_pack",
                extension_id="skill_pack.ops.review",
            ),
            "skill_names": ["ops-review"],
        },
        filename="extension.json",
    )

    report = ExtensionLoader().load(
        [
            ExtensionSource(source_id="builtin", source_type="builtin", root_path=builtin_root),
            ExtensionSource(source_id="private", source_type="private", root_path=private_root),
        ]
    )

    assert {item.extension_id for item in report.loaded} == {
        "plugin.feishu.delivery",
        "skill_pack.ops.review",
    }
    assert report.failures == ()


def test_loader_surfaces_missing_dependency_clearly(tmp_path: Path) -> None:
    source_root = tmp_path / "local"
    _write_manifest(
        source_root,
        "plugin-dependent",
        {
            **_extension_payload(
                extension_type="plugin",
                extension_id="plugin.depends.on.missing",
            ),
            "extension": {
                **_extension_payload(
                    extension_type="plugin",
                    extension_id="plugin.depends.on.missing",
                )["extension"],
                "dependencies": ["plugin.not.loaded"],
            },
        },
    )

    report = ExtensionLoader().load(
        [ExtensionSource(source_id="local", source_type="local", root_path=source_root)]
    )

    assert len(report.loaded) == 1
    assert len(report.failures) == 1
    assert report.failures[0].code == "missing_dependency"
    assert "plugin.not.loaded" in report.failures[0].message


def test_loader_surfaces_manifest_validation_errors_clearly(tmp_path: Path) -> None:
    source_root = tmp_path / "local"
    _write_manifest(
        source_root,
        "bad-manifest",
        {
            "extension": {
                "extension_id": "plugin.bad",
                "extension_type": "plugin",
                "publisher": "openhive",
            }
        },
    )

    report = ExtensionLoader().load(
        [ExtensionSource(source_id="local", source_type="local", root_path=source_root)]
    )

    assert report.loaded == ()
    assert len(report.failures) == 1
    assert report.failures[0].code == "manifest_validation_error"
    assert "version" in report.failures[0].message.lower()


def test_loader_validates_bundle_and_blueprint_references(tmp_path: Path) -> None:
    source_root = tmp_path / "local"
    _write_manifest(
        source_root,
        "bundle",
        {
            **_extension_payload(
                extension_type="bundle",
                extension_id="bundle.ops.review",
            ),
            "included_extensions": ["skill_pack.ops.review"],
        },
    )
    _write_manifest(
        source_root,
        "blueprint",
        {
            **_extension_payload(
                extension_type="blueprint",
                extension_id="blueprint.ops.review",
            ),
            "archetype": "reviewer",
            "interaction_modes": ["workflow"],
            "trust_model": "token_bound",
            "default_bundle_ids": ["bundle.ops.review"],
            "default_extension_ids": ["skill_pack.ops.review"],
            "default_channel_provider_ids": [],
        },
    )

    report = ExtensionLoader().load(
        [ExtensionSource(source_id="local", source_type="local", root_path=source_root)]
    )

    assert {failure.code for failure in report.failures} == {
        "missing_included_extension",
        "missing_default_extension",
    }


def test_loader_rejects_duplicate_extension_ids_across_sources(tmp_path: Path) -> None:
    builtin_root = tmp_path / "builtin"
    local_root = tmp_path / "local"
    payload = _extension_payload(extension_type="plugin", extension_id="plugin.duplicate")

    _write_manifest(builtin_root, "builtin-plugin", payload)
    _write_manifest(local_root, "local-plugin", payload)

    report = ExtensionLoader().load(
        [
            ExtensionSource(source_id="builtin", source_type="builtin", root_path=builtin_root),
            ExtensionSource(source_id="local", source_type="local", root_path=local_root),
        ]
    )

    assert len(report.loaded) == 1
    assert len(report.failures) == 1
    assert report.failures[0].code == "duplicate_extension_id"
    assert report.failures[0].extension_id == "plugin.duplicate"
