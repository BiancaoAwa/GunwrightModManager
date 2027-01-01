"""Built-in components shipped with GunwrightModManager.

The manager carries the BepInEx runtime, the standalone Gunwright Mod API
assemblies (the closed-source OWO-GW internal core host, the AGPL-3.0-only
interface assembly and the AGPL-3.0-only external API module) and the native
Gunwright Mod Hub plugin.  The Mod API is developed in its own repository with
normalized interfaces, a provider registry and an external module loaded by the
core; the three compiled assemblies are bundled here as one package.
On GUI startup (and after the game directory changes) missing components are
written through the regular installer so they show up in ``installed.json``
like any other managed package.
"""

from __future__ import annotations

import logging
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..domain.models import (
    MODLOADER_KIND,
    PreparedFile,
    PreparedPackage,
    PreparedPlan,
    RegistryPackage,
    ReleaseInfo,
    ResolutionPlan,
    ResolvedPackage,
)
from ..domain.semver import Version
from ..infrastructure.dll_metadata import read_dll_metadata
from ..infrastructure.game_locator import is_game_directory
from ..infrastructure.manager_paths import manager_path_file
from ..utilities.checksums import sha256_file
from ..utilities.processes import gunwright_is_running
from .local_import import (
    BEPINEX_LOADER_ID,
    bepinex_installed,
    bundled_loader_package,
)

LOGGER = logging.getLogger(__name__)

MODHUB_DLL_NAME = "GunwrightModHub.dll"
MODAPI_DLL_NAME = "GunwrightModAPI.dll"
MODAPI_CORE_DLL_NAME = "GunwrightModAPI.Core.dll"
MODAPI_CONTRACTS_DLL_NAME = "GunwrightModAPI.Contracts.dll"
BEPINEX_ARCHIVE_NAME = "BepInExLoader.zip"
MODHUB_TARGET = "BepInEx/plugins/GunwrightModHub.dll"
MODAPI_TARGET = "BepInEx/plugins/GunwrightModAPI.dll"
MODAPI_CORE_TARGET = "BepInEx/plugins/GunwrightModAPI.Core.dll"
MODAPI_CONTRACTS_TARGET = "BepInEx/plugins/GunwrightModAPI.Contracts.dll"
MODHUB_FALLBACK_ID = "local.gunwright.modhub"
MODHUB_FALLBACK_NAME = "Gunwright Mod Hub"
MODHUB_FALLBACK_VERSION = "0.1.0"
MODAPI_FALLBACK_ID = "local.gunwright.modapi"
MODAPI_FALLBACK_NAME = "Gunwright Mod API"
MODAPI_FALLBACK_VERSION = "0.1.0"


@dataclass(frozen=True)
class BundledFile:
    source_name: str
    target: str


@dataclass(frozen=True)
class BundledPlugin:
    dll_name: str
    files: tuple[BundledFile, ...]
    fallback_id: str
    fallback_name: str
    fallback_version: str
    tag: str


BUNDLED_PLUGINS: tuple[BundledPlugin, ...] = (
    BundledPlugin(
        dll_name=MODAPI_CORE_DLL_NAME,
        files=(
            BundledFile(MODAPI_CORE_DLL_NAME, MODAPI_CORE_TARGET),
            BundledFile(MODAPI_CONTRACTS_DLL_NAME, MODAPI_CONTRACTS_TARGET),
            BundledFile(MODAPI_DLL_NAME, MODAPI_TARGET),
        ),
        fallback_id=MODAPI_FALLBACK_ID,
        fallback_name=MODAPI_FALLBACK_NAME,
        fallback_version=MODAPI_FALLBACK_VERSION,
        tag="modapi",
    ),
    BundledPlugin(
        dll_name=MODHUB_DLL_NAME,
        files=(BundledFile(MODHUB_DLL_NAME, MODHUB_TARGET),),
        fallback_id=MODHUB_FALLBACK_ID,
        fallback_name=MODHUB_FALLBACK_NAME,
        fallback_version=MODHUB_FALLBACK_VERSION,
        tag="modhub",
    ),
)


@dataclass(frozen=True)
class BundledProvisionResult:
    loader_installed: bool = False
    loader_version: str = ""
    mod_installed: bool = False
    mod_version: str = ""
    skipped: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "loader_installed": self.loader_installed,
            "loader_version": self.loader_version,
            "mod_installed": self.mod_installed,
            "mod_version": self.mod_version,
            "skipped": self.skipped,
        }


def bundled_resources_dir() -> Path | None:
    """Locate ``resources/builtin`` in a frozen build or a source checkout."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "resources" / "builtin")
    candidates.append(Path(__file__).resolve().parents[2] / "resources" / "builtin")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def _manager_entry_path() -> Path | None:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    entry = Path(sys.argv[0]).expanduser()
    try:
        if entry.is_file() and entry.suffix.lower() == ".py":
            return entry.resolve()
    except OSError:
        pass
    fallback = Path(__file__).resolve().parents[2] / "modman.py"
    return fallback if fallback.is_file() else None


def record_manager_entry(game_dir: str | Path, *, entry: str | Path | None = None) -> Path | None:
    """Write the manager entry path into the game's state dir for the in-game shell mod."""
    target_path = Path(entry).expanduser().resolve() if entry is not None else _manager_entry_path()
    if target_path is None:
        return None
    try:
        target = manager_path_file(Path(game_dir))
        target.parent.mkdir(parents=True, exist_ok=True)
        text = str(target_path)
        existing = None
        if target.is_file():
            try:
                existing = target.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeError):
                existing = None
        if existing != text:
            target.write_text(text + "\n", encoding="utf-8")
        return target
    except OSError as exc:
        LOGGER.debug("could not record manager path for %s: %s", game_dir, exc)
        return None


def _clean_version(value: str | None, fallback: str) -> str:
    text = str(value or "").strip()
    match = re.search(r"\d+(?:\.\d+){1,3}", text)
    if not match:
        return fallback
    parts = match.group(0).split(".")
    while len(parts) > 3 and parts[-1] == "0":
        parts.pop()
    candidate = ".".join(parts[:3])
    try:
        Version.parse(candidate)
    except Exception:
        return fallback
    return candidate


def _plugin_identity(dll_path: Path, plugin: BundledPlugin) -> tuple[str, str, str]:
    package_id = plugin.fallback_id
    name = plugin.fallback_name
    version = plugin.fallback_version
    try:
        metadata = read_dll_metadata(dll_path)
    except Exception as exc:  # noqa: BLE001 - metadata is optional; fall back to constants
        LOGGER.debug("bundled %s metadata unreadable: %s", plugin.tag, exc)
        return package_id, name, version
    if metadata.plugin_guid:
        package_id = metadata.plugin_guid
    if metadata.plugin_name:
        name = metadata.plugin_name
    if metadata.plugin_version:
        version = _clean_version(metadata.plugin_version, version)
    return package_id, name, version


def _modhub_identity(dll_path: Path) -> tuple[str, str, str]:
    plugin = next(item for item in BUNDLED_PLUGINS if item.dll_name == MODHUB_DLL_NAME)
    return _plugin_identity(dll_path, plugin)


def _modhub_package(
        package_id: str,
        name: str,
        version: str,
        *,
        tags: tuple[str, ...] = ("builtin", "modhub"),
) -> RegistryPackage:
    return RegistryPackage(
        id=package_id,
        name=name,
        authors=("BiancaoAwa",),
        repository="",
        license="",
        display_name={"en": name, "zh": name},
        description={},
        release={},
        dependencies=(),
        install={},
        category="utility",
        tags=tags,
    )


def _resolved(package: RegistryPackage, version: str) -> ResolvedPackage:
    release = ReleaseInfo(
        id=0,
        tag=f"builtin-{version}",
        version=Version.parse(version),
        prerelease=False,
        published_at="",
        assets=(),
    )
    return ResolvedPackage(package=package, release=release, dependency_ids=())


def _bundled_file_up_to_date(target: Path, bundled_sha: str) -> bool:
    disabled = target.with_name(target.name + ".disable")
    if target.is_file() and sha256_file(target) == bundled_sha:
        return True
    # Respect a disabled install: the manager toggles by renaming the DLL.
    return disabled.is_file() and sha256_file(disabled) == bundled_sha


def _bundled_plugin_up_to_date(
        records: dict[str, dict[str, object]],
        package_id: str,
        version: str,
        files: list[dict[str, object]],
) -> bool:
    record = records.get(package_id)
    if not record or str(record.get("version") or "") != version:
        return False
    return all(
        _bundled_file_up_to_date(item["target"], str(item["sha256"]))  # type: ignore[arg-type]
        for item in files
    )


def ensure_bundled_components(
        service: object,
        game_dir: str | Path,
        *,
        resources_dir: str | Path | None = None,
) -> BundledProvisionResult:
    """Install missing or incomplete bundled components and repair broken installs.

    The bundled BepInEx runtime, Gunwright Mod API assemblies (closed OWO-GW
    internal core, AGPL interface assembly and AGPL external module) and
    Gunwright Mod Hub plugin are checked and rewrites happen through the
    regular installer so they show up in ``installed.json`` like any other
    managed package.  If anything needs
    writing while the game is running, provisioning is skipped instead of
    interrupting the game.
    """
    root = Path(game_dir).expanduser()
    if not root.is_dir() or not is_game_directory(root):
        return BundledProvisionResult(skipped="game_not_found")
    record_manager_entry(root)

    bundled_root = Path(resources_dir) if resources_dir else bundled_resources_dir()
    if bundled_root is None or not bundled_root.is_dir():
        return BundledProvisionResult(skipped="bundled_resources_missing")
    loader_archive = bundled_root / BEPINEX_ARCHIVE_NAME
    missing_resources = [
        bundled_file.source_name
        for plugin in BUNDLED_PLUGINS
        for bundled_file in plugin.files
        if not (bundled_root / bundled_file.source_name).is_file()
    ]
    if not loader_archive.is_file():
        missing_resources.append(BEPINEX_ARCHIVE_NAME)
    if missing_resources:
        LOGGER.warning("bundled resources incomplete: missing %s", ", ".join(missing_resources))
        return BundledProvisionResult(skipped="bundled_resources_missing")

    installer_factory = getattr(service, "_installer_for", None)
    if not callable(installer_factory):
        return BundledProvisionResult(skipped="service_unavailable")
    installer = installer_factory(root)
    state = installer.state_store.load()
    records = state.get("packages") if isinstance(state, dict) else None
    if not isinstance(records, dict):
        records = {}

    plugin_states: list[dict[str, object]] = []
    for plugin in BUNDLED_PLUGINS:
        dll_path = bundled_root / plugin.dll_name
        package_id, name, version = _plugin_identity(dll_path, plugin)
        file_states: list[dict[str, object]] = []
        for bundled_file in plugin.files:
            source_path = bundled_root / bundled_file.source_name
            file_states.append({
                "source_name": bundled_file.source_name,
                "source_path": source_path,
                "sha256": sha256_file(source_path),
                "target": root / bundled_file.target,
                "target_rel": bundled_file.target,
            })
        plugin_states.append({
            "plugin": plugin,
            "dll_path": dll_path,
            "package_id": package_id,
            "name": name,
            "version": version,
            "files": file_states,
            "needed": not _bundled_plugin_up_to_date(records, package_id, version, file_states),
        })
    needed_plugins = [state for state in plugin_states if bool(state["needed"])]
    hub_state = next(
        state for state in plugin_states
        if state["plugin"].dll_name == MODHUB_DLL_NAME  # type: ignore[union-attr]
    )
    hub_version = str(hub_state["version"])

    loader_needed = not bepinex_installed(root)
    blocking_loader = ""
    if loader_needed:
        for record_id, info in records.items():
            if record_id == BEPINEX_LOADER_ID or not isinstance(info, dict):
                continue
            if str(info.get("kind") or "") == MODLOADER_KIND:
                blocking_loader = str(record_id)
                break
    if blocking_loader:
        LOGGER.info("bundled BepInEx skipped: another modloader is managed (%s)", blocking_loader)
        loader_needed = False
        if needed_plugins:
            return BundledProvisionResult(skipped="conflicting_loader")

    if not loader_needed and not needed_plugins:
        return BundledProvisionResult(skipped="up_to_date")
    if gunwright_is_running(root):
        return BundledProvisionResult(skipped="game_running")

    loader_version = ""
    with tempfile.TemporaryDirectory(prefix="gw-bundled-") as directory:
        work_dir = Path(directory)
        resolved_list: list[ResolvedPackage] = []
        prepared_packages: list[PreparedPackage] = []
        roots: list[str] = []

        if loader_needed:
            loader_prepared, loader_resolved, loader_version = bundled_loader_package(
                loader_archive, work_dir / "loader",
            )
            resolved_list.append(loader_resolved)
            prepared_packages.append(loader_prepared)
            roots.append(BEPINEX_LOADER_ID)

        for state in needed_plugins:
            plugin = state["plugin"]
            package_id = str(state["package_id"])
            version = str(state["version"])
            resolved_package = _resolved(
                _modhub_package(
                    package_id,
                    str(state["name"]),
                    version,
                    tags=("builtin", plugin.tag),  # type: ignore[union-attr]
                ),
                version,
            )
            prepared_files: list[PreparedFile] = []
            staged_dir = work_dir / package_id
            staged_dir.mkdir(parents=True, exist_ok=True)
            for file_state in state["files"]:  # type: ignore[attr-defined]
                source_name = str(file_state["source_name"])
                staged = staged_dir / source_name
                shutil.copyfile(file_state["source_path"], staged)
                prepared_files.append(PreparedFile(
                    package_id=package_id,
                    source=staged,
                    source_name=source_name,
                    target=str(file_state["target_rel"]),
                    sha256=str(file_state["sha256"]),
                ))
            resolved_list.append(resolved_package)
            prepared_packages.append(PreparedPackage(resolved=resolved_package, files=prepared_files))
            roots.append(package_id)

        root_id = str(needed_plugins[0]["package_id"]) if needed_plugins else BEPINEX_LOADER_ID
        plan = PreparedPlan(
            resolution=ResolutionPlan(
                root_id=root_id,
                packages=tuple(resolved_list),
                roots=tuple(roots),
            ),
            packages=prepared_packages,
            work_dir=work_dir,
            install_directories={},
        )
        warnings = installer.apply(plan, root, force_conflicts=True)
        for warning in warnings:
            LOGGER.warning("bundled component install warning: %s", warning)

    installed_names = ", ".join(
        str(state["package_id"]) for state in needed_plugins
    ) or "none"
    LOGGER.info(
        "bundled components provisioned: loader=%s plugins=%s game_dir=%s",
        loader_needed, installed_names, root,
    )
    return BundledProvisionResult(
        loader_installed=loader_needed,
        loader_version=loader_version,
        mod_installed=bool(needed_plugins),
        mod_version=hub_version,
    )
