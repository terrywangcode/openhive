"""Local extension loading and manifest validation helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from hive.extensions.models import (
    BlueprintManifest,
    BundleManifest,
    ExtensionManifestModel,
    ExtensionType,
    parse_extension_manifest,
)

ManifestFilename = Literal[
    "extension.json",
    "extension.yaml",
    "extension.yml",
    "manifest.json",
    "manifest.yaml",
    "manifest.yml",
]

_MANIFEST_FILENAMES: tuple[ManifestFilename, ...] = (
    "extension.json",
    "extension.yaml",
    "extension.yml",
    "manifest.json",
    "manifest.yaml",
    "manifest.yml",
)


class ExtensionSource(BaseModel):
    """One filesystem source scanned for extension manifests."""

    model_config = ConfigDict(frozen=True)

    source_id: str = Field(min_length=1, max_length=120)
    source_type: Literal["builtin", "local", "private"]
    root_path: Path


class LoadedExtension(BaseModel):
    """Successfully loaded extension manifest plus source metadata."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    source_type: Literal["builtin", "local", "private"]
    manifest_path: Path
    directory_path: Path
    manifest: ExtensionManifestModel

    @property
    def extension_id(self) -> str:
        extension = self.manifest.extension if hasattr(self.manifest, "extension") else self.manifest
        return extension.extension_id

    @property
    def extension_type(self) -> ExtensionType:
        extension = self.manifest.extension if hasattr(self.manifest, "extension") else self.manifest
        return extension.extension_type


class ExtensionLoadFailure(BaseModel):
    """Clear validation or discovery failure for one manifest candidate."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    source_type: Literal["builtin", "local", "private"]
    code: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1)
    manifest_path: Path | None = None
    extension_id: str | None = None


class ExtensionLoadReport(BaseModel):
    """Deterministic report of loaded manifests and surfaced failures."""

    model_config = ConfigDict(frozen=True)

    loaded: tuple[LoadedExtension, ...] = Field(default_factory=tuple)
    failures: tuple[ExtensionLoadFailure, ...] = Field(default_factory=tuple)

    def require_success(self) -> tuple[LoadedExtension, ...]:
        """Return loaded extensions or raise with a readable failure summary."""
        if not self.failures:
            return self.loaded
        lines = [f"{failure.code}: {failure.message}" for failure in self.failures]
        raise ValueError("Extension load failed:\n" + "\n".join(lines))


class ExtensionLoader:
    """Scan local roots, parse extension manifests, and validate references."""

    def load(self, sources: list[ExtensionSource]) -> ExtensionLoadReport:
        loaded: list[LoadedExtension] = []
        failures: list[ExtensionLoadFailure] = []
        seen_ids: dict[str, LoadedExtension] = {}

        for source in sources:
            for manifest_path in self._discover_manifest_paths(source.root_path):
                payload, parse_error = self._read_manifest_payload(manifest_path)
                if parse_error is not None:
                    failures.append(
                        ExtensionLoadFailure(
                            source_id=source.source_id,
                            source_type=source.source_type,
                            code="manifest_parse_error",
                            message=parse_error,
                            manifest_path=manifest_path,
                        )
                    )
                    continue
                try:
                    manifest = parse_extension_manifest(payload)
                except Exception as exc:
                    failures.append(
                        ExtensionLoadFailure(
                            source_id=source.source_id,
                            source_type=source.source_type,
                            code="manifest_validation_error",
                            message=str(exc),
                            manifest_path=manifest_path,
                        )
                    )
                    continue

                record = LoadedExtension(
                    source_id=source.source_id,
                    source_type=source.source_type,
                    manifest_path=manifest_path,
                    directory_path=manifest_path.parent,
                    manifest=manifest,
                )
                duplicate = seen_ids.get(record.extension_id)
                if duplicate is not None:
                    failures.append(
                        ExtensionLoadFailure(
                            source_id=source.source_id,
                            source_type=source.source_type,
                            code="duplicate_extension_id",
                            message=(
                                f"Extension id {record.extension_id!r} is already provided by "
                                f"{duplicate.manifest_path}."
                            ),
                            manifest_path=manifest_path,
                            extension_id=record.extension_id,
                        )
                    )
                    continue

                seen_ids[record.extension_id] = record
                loaded.append(record)

        failures.extend(self._validate_references(loaded))
        return ExtensionLoadReport(loaded=tuple(loaded), failures=tuple(failures))

    @staticmethod
    def _discover_manifest_paths(root_path: Path) -> tuple[Path, ...]:
        if not root_path.exists():
            return ()
        discovered: set[Path] = set()
        for filename in _MANIFEST_FILENAMES:
            discovered.update(path.resolve() for path in root_path.rglob(filename))
        return tuple(sorted(discovered))

    @staticmethod
    def _read_manifest_payload(manifest_path: Path) -> tuple[dict[str, object], str | None]:
        try:
            raw_text = manifest_path.read_text(encoding="utf-8")
        except OSError as exc:
            return {}, f"Failed to read manifest {manifest_path}: {exc}"

        try:
            if manifest_path.suffix == ".json":
                payload = json.loads(raw_text)
            else:
                payload = yaml.safe_load(raw_text)
        except Exception as exc:
            return {}, f"Failed to parse manifest {manifest_path.name}: {exc}"

        if not isinstance(payload, dict):
            return {}, f"Manifest {manifest_path.name} must parse to an object."
        return payload, None

    @staticmethod
    def _validate_references(loaded: list[LoadedExtension]) -> list[ExtensionLoadFailure]:
        failures: list[ExtensionLoadFailure] = []
        loaded_by_id = {item.extension_id: item for item in loaded}

        for item in loaded:
            extension = item.manifest.extension if hasattr(item.manifest, "extension") else item.manifest
            for dependency_id in extension.dependencies:
                if dependency_id not in loaded_by_id:
                    failures.append(
                        ExtensionLoadFailure(
                            source_id=item.source_id,
                            source_type=item.source_type,
                            code="missing_dependency",
                            message=(
                                f"Extension {item.extension_id!r} depends on {dependency_id!r}, "
                                "but that dependency was not loaded."
                            ),
                            manifest_path=item.manifest_path,
                            extension_id=item.extension_id,
                        )
                    )

            if isinstance(item.manifest, BundleManifest):
                failures.extend(
                    ExtensionLoader._validate_bundle_references(item, loaded_by_id)
                )
            if isinstance(item.manifest, BlueprintManifest):
                failures.extend(
                    ExtensionLoader._validate_blueprint_references(item, loaded_by_id)
                )

        return failures

    @staticmethod
    def _validate_bundle_references(
        item: LoadedExtension,
        loaded_by_id: dict[str, LoadedExtension],
    ) -> list[ExtensionLoadFailure]:
        failures: list[ExtensionLoadFailure] = []
        manifest = item.manifest
        assert isinstance(manifest, BundleManifest)

        for extension_id in manifest.included_extensions:
            if extension_id not in loaded_by_id:
                failures.append(
                    ExtensionLoadFailure(
                        source_id=item.source_id,
                        source_type=item.source_type,
                        code="missing_included_extension",
                        message=(
                            f"Bundle {item.extension_id!r} includes {extension_id!r}, "
                            "but that extension was not loaded."
                        ),
                        manifest_path=item.manifest_path,
                        extension_id=item.extension_id,
                    )
                )
        return failures

    @staticmethod
    def _validate_blueprint_references(
        item: LoadedExtension,
        loaded_by_id: dict[str, LoadedExtension],
    ) -> list[ExtensionLoadFailure]:
        failures: list[ExtensionLoadFailure] = []
        manifest = item.manifest
        assert isinstance(manifest, BlueprintManifest)

        for bundle_id in manifest.default_bundle_ids:
            bundle = loaded_by_id.get(bundle_id)
            if bundle is None:
                failures.append(
                    ExtensionLoadFailure(
                        source_id=item.source_id,
                        source_type=item.source_type,
                        code="missing_default_bundle",
                        message=(
                            f"Blueprint {item.extension_id!r} references bundle {bundle_id!r}, "
                            "but that bundle was not loaded."
                        ),
                        manifest_path=item.manifest_path,
                        extension_id=item.extension_id,
                    )
                )
            elif bundle.extension_type != ExtensionType.BUNDLE:
                failures.append(
                    ExtensionLoadFailure(
                        source_id=item.source_id,
                        source_type=item.source_type,
                        code="invalid_default_bundle",
                        message=(
                            f"Blueprint {item.extension_id!r} references {bundle_id!r} as a bundle, "
                            f"but the loaded extension type is {bundle.extension_type.value!r}."
                        ),
                        manifest_path=item.manifest_path,
                        extension_id=item.extension_id,
                    )
                )

        for extension_id in manifest.default_extension_ids:
            if extension_id not in loaded_by_id:
                failures.append(
                    ExtensionLoadFailure(
                        source_id=item.source_id,
                        source_type=item.source_type,
                        code="missing_default_extension",
                        message=(
                            f"Blueprint {item.extension_id!r} references extension {extension_id!r}, "
                            "but that extension was not loaded."
                        ),
                        manifest_path=item.manifest_path,
                        extension_id=item.extension_id,
                    )
                )
        return failures
