"""Import locally downloaded mod ZIP archives into a Gunwright game directory.

Full mod releases often bundle a BepInEx runtime next to the actual plugin. The
importer installs only the plugin payload into ``BepInEx/plugins`` (or
``BepInEx/patchers``). When the game does not have BepInEx yet and the archive
contains a complete runtime, that runtime is registered as the regular
``bepinex.bepinex-be`` modloader package as well.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from ..domain.models import (    MODLOADER_KIND,
    PreparedFile,
    PreparedPackage,
    PreparedPlan,
    RegistryPackage,
    ReleaseInfo,
    ResolutionPlan,
    ResolvedPackage,
)
from ..domain.semver import Version
from ..domain.errors import ScanError
from ..infrastructure.dll_metadata import read_dll_metadata
from ..utilities.archive_safety import (
    MAX_ARCHIVE_FILES,
    MAX_ARCHIVE_FILE_BYTES,
    MAX_ARCHIVE_TOTAL_BYTES,
    MAX_COMPRESSION_RATIO,
)
from ..utilities.package_paths import validate_relative_path

BEPINEX_LOADER_ID = "bepinex.bepinex-be"
BEPINEX_LOADER_VERSION_FALLBACK = "6.0.0"
_STRUCTURE_ROOTS = frozenset({"bepinex", "plugins", "patchers", "mods", "userlibs", "dotnet"})
_LOADER_BEPINEX_DIRS = frozenset({"core", "interop", "unity-libs", "config"})
_ROOT_PROXY_FILES = frozenset({"winhttp.dll", "doorstop_config.ini", ".doorstop_version"})
_IGNORED_PARTS = frozenset({"__macosx", ".ds_store"})


class LocalImportError(Exception):
    """Base error for local ZIP import."""


class InvalidArchiveError(LocalImportError):
    """The file is not a safe, readable ZIP archive."""


class NoPluginFilesError(LocalImportError):
    """The archive contains no installable plugin DLL."""


@dataclass(frozen=True)
class ZipEntry:
    info: zipfile.ZipInfo
    archive_name: str
    path: str
    target: str
    kind: str  # "plugin" or "loader"
    size: int


@dataclass(frozen=True)
class LocalImportPreview:
    archive_name: str
    package_id: str
    name: str
    version: str
    plugin_guid: str
    files: tuple[ZipEntry, ...]
    skipped_runtime: int
    skipped_other: int
    bundled_bepinex: bool
    bepinex_installed: bool
    install_bepinex: bool
    bepinex_version: str = ""
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def to_payload(self) -> dict[str, object]:
        return {
            "archive": self.archive_name,
            "package_id": self.package_id,
            "name": self.name,
            "version": self.version,
            "plugin_guid": self.plugin_guid,
            "files": [
                {"target": item.target, "size": item.size, "kind": item.kind}
                for item in self.files
            ],
            "skipped_runtime": self.skipped_runtime,
            "skipped_other": self.skipped_other,
            "bundled_bepinex": self.bundled_bepinex,
            "bepinex_installed": self.bepinex_installed,
            "install_bepinex": self.install_bepinex,
            "bepinex_version": self.bepinex_version,
            "warnings": list(self.warnings),
        }


def _metadata_name(info: zipfile.ZipInfo) -> str:
    """Decode Windows ZIP names created without the UTF-8 flag (often GBK)."""
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        raw = name.encode("cp437")
    except UnicodeEncodeError:
        return name
    for encoding in ("gbk", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return name


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return mode == 0o120000


def _read_members(archive: Path) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    try:
        handle = zipfile.ZipFile(archive)
    except (OSError, zipfile.BadZipFile) as exc:
        raise InvalidArchiveError(str(exc)) from exc
    with handle:
        infos = [info for info in handle.infolist() if not info.is_dir()]
        if len(infos) > MAX_ARCHIVE_FILES:
            raise InvalidArchiveError("archive has too many files")
        total = 0
        members: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
        for info in infos:
            if _is_symlink(info):
                raise InvalidArchiveError("archive contains a symbolic link")
            raw_name = _metadata_name(info).replace("\\", "/")
            if raw_name.endswith("/"):
                continue
            try:
                path = validate_relative_path(raw_name)
            except Exception as exc:  # ScanError is a plain domain exception
                raise InvalidArchiveError(f"unsafe archive path: {raw_name}") from exc
            if any(part.casefold() in _IGNORED_PARTS for part in path.parts):
                continue
            if info.file_size > MAX_ARCHIVE_FILE_BYTES:
                raise InvalidArchiveError("archive member is too large")
            if (
                info.file_size > 1024 * 1024
                and info.compress_size > 0
                and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO
            ):
                raise InvalidArchiveError("archive member has an unsafe compression ratio")
            total += info.file_size
            if total > MAX_ARCHIVE_TOTAL_BYTES:
                raise InvalidArchiveError("archive expands beyond the size limit")
            members.append((info, path))
        return members


def _strip_wrapper(parts: list[tuple[zipfile.ZipInfo, PurePosixPath]]) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    if not parts:
        return parts
    firsts = {path.parts[0] for _, path in parts}
    if len(firsts) != 1 or any(len(path.parts) < 2 for _, path in parts):
        return parts
    top = next(iter(firsts))
    if top.casefold() in _STRUCTURE_ROOTS:
        return parts
    return [(info, PurePosixPath(*path.parts[1:])) for info, path in parts]


def _classify(path: PurePosixPath) -> tuple[str, str] | None:
    """Map an archive path to a game-relative target.

    Returns ``(kind, target)`` where kind is ``plugin`` or ``loader``, or
    ``None`` for files that are not part of a BepInEx package payload.
    """
    parts = path.parts
    lowered = [part.casefold() for part in parts]
    name = parts[-1]
    lname = name.casefold()
    if lowered[0] in _ROOT_PROXY_FILES:
        return ("loader", lowered[0])
    if lowered[0] == "dotnet":
        return ("loader", "/".join(("dotnet", *parts[1:])))
    if lowered[0] == "bepinex":
        if len(parts) >= 3 and lowered[1] in _LOADER_BEPINEX_DIRS:
            return ("loader", "/".join(("BepInEx", parts[1], *parts[2:])))
        if len(parts) >= 3 and lowered[1] in {"plugins", "patchers"}:
            category = "plugins" if lowered[1] == "plugins" else "patchers"
            return ("plugin", "/".join(("BepInEx", category, *parts[2:])))
    if len(parts) >= 2 and lowered[0] in {"plugins", "patchers"}:
        category = "plugins" if lowered[0] == "plugins" else "patchers"
        return ("plugin", "/".join(("BepInEx", category, *parts[1:])))
    if len(parts) == 1 and (lname.endswith(".dll") or lname.endswith(".pdb")):
        return ("plugin", f"BepInEx/plugins/{name}")
    return None


def _fallback_plugins(
    members: list[tuple[zipfile.ZipInfo, PurePosixPath]],
) -> list[tuple[zipfile.ZipInfo, PurePosixPath, str]]:
    """Handle archives where the plugin lives in a nested folder outside BepInEx."""
    found: list[tuple[zipfile.ZipInfo, PurePosixPath, str]] = []
    used_names: dict[str, int] = {}
    for info, path in members:
        if path.suffix.casefold() != ".dll":
            continue
        if any(part.casefold() in _ROOT_PROXY_FILES for part in (path.name,)):
            continue
        # Skip DLLs that belong to the bundled runtime.
        lowered = [part.casefold() for part in path.parts]
        if lowered[0] == "dotnet":
            continue
        if lowered[0] == "bepinex" and len(path.parts) >= 3 and lowered[1] in _LOADER_BEPINEX_DIRS:
            continue
        relative = path.as_posix()
        base = path.name
        count = used_names.get(base.casefold(), 0)
        used_names[base.casefold()] = count + 1
        if count:
            relative = f"{path.parent.name}/{path.name}" if path.parent.name else f"{count}/{path.name}"
        found.append((info, path, f"BepInEx/plugins/{relative}"))
    return found


@dataclass(frozen=True)
class _Scan:
    entries: tuple[ZipEntry, ...]
    plugin_entries: tuple[ZipEntry, ...]
    plugin_files: tuple[ZipEntry, ...]
    loader_entries: tuple[ZipEntry, ...]
    skipped_runtime: int
    skipped_other: int
    bundled_bepinex: bool


def _scan_archive(archive: Path) -> _Scan:
    members = _strip_wrapper(_read_members(archive))
    entries: list[ZipEntry] = []
    for info, path in members:
        classified = _classify(path)
        if classified is None:
            continue
        kind, target = classified
        entries.append(
            ZipEntry(
                info=info,
                archive_name=path.as_posix(),
                path=path.as_posix(),
                target=target,
                kind=kind,
                size=int(info.file_size),
            )
        )
    plugin_entries = [entry for entry in entries if entry.kind == "plugin" and entry.target.casefold().endswith(".dll")]
    if not plugin_entries:
        # Fall back to any DLL outside the loader runtime, preserving its
        # relative location for archives that ship a plain plugin folder.
        loader_names = {entry.archive_name.casefold() for entry in entries if entry.kind == "loader"}
        for info, path, target in _fallback_plugins(members):
            if path.as_posix().casefold() in loader_names:
                continue
            entries.append(
                ZipEntry(
                    info=info,
                    archive_name=path.as_posix(),
                    path=path.as_posix(),
                    target=target,
                    kind="plugin",
                    size=int(info.file_size),
                )
            )
            if target.casefold().endswith(".dll"):
                plugin_entries.append(entries[-1])
    loader_entries = [entry for entry in entries if entry.kind == "loader"]
    plugin_targets = {entry.target for entry in plugin_entries}
    # Include companion files (pdb, assets) when the fallback routed a nested folder.
    if plugin_entries and any("/" in entry.target.removeprefix("BepInEx/plugins/") for entry in plugin_entries):
        plugin_dirs = {
            str(PurePosixPath(entry.target).parent).casefold()
            for entry in plugin_entries
        }
        for info, path in members:
            if path.suffix.casefold() not in {".pdb", ".json", ".kk", ".png", ".jpg", ".txt", ".md"}:
                continue
            candidate = f"BepInEx/plugins/{path.as_posix()}"
            parent = str(PurePosixPath(candidate).parent).casefold()
            if parent in plugin_dirs and candidate not in plugin_targets:
                entries.append(
                    ZipEntry(
                        info=info,
                        archive_name=path.as_posix(),
                        path=path.as_posix(),
                        target=candidate,
                        kind="plugin",
                        size=int(info.file_size),
                    )
                )
                plugin_targets.add(candidate)
    plugin_files = sorted(
        (entry for entry in entries if entry.kind == "plugin"),
        key=lambda item: item.target,
    )
    loader_entries = sorted(
        (entry for entry in entries if entry.kind == "loader"),
        key=lambda item: item.target,
    )
    has_core = any(
        entry.target.casefold().startswith("bepinex/core/") and entry.target.casefold().endswith(".dll")
        for entry in loader_entries
    )
    has_proxy = any(entry.target.casefold() in {"winhttp.dll", "doorstop_config.ini"} for entry in loader_entries)
    bundled = has_core and has_proxy
    if not bundled:
        loader_entries = []
    runtime_count = sum(1 for entry in entries if entry.kind == "loader")
    other_count = max(0, len(members) - len(entries))
    if not bundled:
        other_count += runtime_count
    return _Scan(
        entries=tuple(entries),
        plugin_entries=tuple(plugin_entries),
        plugin_files=tuple(plugin_files),
        loader_entries=tuple(loader_entries),
        skipped_runtime=runtime_count,
        skipped_other=other_count,
        bundled_bepinex=bundled,
    )


def _extract_member(handle: zipfile.ZipFile, entry: ZipEntry, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with handle.open(entry.info) as source, destination.open("wb") as target:
        while True:
            chunk = source.read(1024 * 256)
            if not chunk:
                break
            target.write(chunk)


def _bepinex_installed(game_dir: Path) -> bool:
    proxy = (game_dir / "winhttp.dll").is_file()
    doorstop = (game_dir / "doorstop_config.ini").is_file()
    core = game_dir / "BepInEx" / "core"
    return proxy and doorstop and core.is_dir() and any(core.glob("BepInEx*.dll"))


def _clean_version(text: str | None, fallback: str = "0.0.0") -> str:
    value = str(text or "").strip()
    value = value.lstrip("vV")
    match = re.match(r"^\d+(?:\.\d+){0,3}(?:-[0-9A-Za-z.-]+)?", value)
    candidate = match.group(0) if match else fallback
    try:
        return str(Version.parse(candidate))
    except ValueError:
        try:
            return str(Version.parse(fallback))
        except ValueError:
            return "0.0.0"


def _plugin_identity(archive: Path, entries: tuple[ZipEntry, ...]) -> tuple[str, str, str, str]:
    """Return (package_id, name, version, plugin_guid) for the primary plugin."""
    metadata = []
    with tempfile.TemporaryDirectory(prefix="gw-import-meta-") as directory, zipfile.ZipFile(archive) as handle:
        for index, entry in enumerate(entries):
            if not entry.target.casefold().endswith(".dll"):
                continue
            staged = Path(directory) / f"{index}.dll"
            _extract_member(handle, entry, staged)
            try:
                metadata.append((entry, read_dll_metadata(staged)))
            except (OSError, ScanError, ValueError):
                continue
    primary = next((item for item in metadata if item[1].plugin_guid), None)
    if primary is None:
        primary = next((item for item in metadata if item[1].gunwright.get("id")), None)
    if primary is None and metadata:
        primary = metadata[0]
    if primary is None:
        stem = archive.stem
        digest = hashlib.sha256(stem.encode("utf-8")).hexdigest()[:8]
        return (f"local.import.{digest}", stem, "0.0.0", "")
    entry, meta = primary
    guid = str(meta.plugin_guid or "").strip()
    if not guid:
        guid = str(meta.gunwright.get("id") or "").strip()
    if guid:
        package_id = guid
    else:
        stem = Path(entry.target).stem or archive.stem
        slug = re.sub(r"[^a-z0-9._-]+", "-", stem.casefold()).strip("-")
        if not slug or not slug.isascii():
            slug = hashlib.sha256(stem.encode("utf-8")).hexdigest()[:8]
        package_id = f"local.import.{slug}"
    name = (
        meta.plugin_name
        or meta.gunwright.get("name")
        or meta.gunwright.get("display_name")
        or meta.assembly_name
        or archive.stem
    )
    version = (
        meta.plugin_version
        or meta.gunwright.get("version")
        or meta.assembly_version
        or meta.file_version
        or "0.0.0"
    )
    return package_id, str(name), _clean_version(version), guid


def _loader_version(archive: Path, entries: tuple[ZipEntry, ...]) -> str:
    candidates = [
        entry for entry in entries
        if entry.target.casefold().endswith("bepinex/core/bepinex.core.dll")
        or entry.target.casefold().endswith("bepinex/core/bepinex.unity.il2cpp.dll")
    ]
    if not candidates:
        candidates = [entry for entry in entries if entry.target.casefold().endswith(".dll")][:1]
    if not candidates:
        return BEPINEX_LOADER_VERSION_FALLBACK
    entry = candidates[0]
    with tempfile.TemporaryDirectory(prefix="gw-import-loader-") as directory, zipfile.ZipFile(archive) as handle:
        staged = Path(directory) / "BepInEx.Core.dll"
        _extract_member(handle, entry, staged)
        try:
            version = read_dll_metadata(staged).file_version
        except (OSError, ScanError, ValueError):
            version = None
    cleaned = _clean_version(version, BEPINEX_LOADER_VERSION_FALLBACK)
    if cleaned == "0.0.0":
        return BEPINEX_LOADER_VERSION_FALLBACK
    # 6.0.0.0 -> 6.0.0
    parts = cleaned.split(".")
    if len(parts) == 4 and parts[3] == "0":
        cleaned = ".".join(parts[:3])
    return cleaned


def _inspect(zip_path: Path, game_dir: Path) -> LocalImportPreview:
    archive = Path(zip_path).expanduser()
    if not archive.is_file() or archive.suffix.casefold() != ".zip":
        raise InvalidArchiveError("a .zip file is required")
    scan = _scan_archive(archive)
    if not scan.plugin_entries:
        raise NoPluginFilesError("no installable plugin DLL found in archive")
    package_id, name, version, plugin_guid = _plugin_identity(archive, scan.plugin_entries)
    loader_version = _loader_version(archive, scan.loader_entries) if scan.bundled_bepinex else ""
    installed = _bepinex_installed(Path(game_dir))
    install_loader = bool(scan.bundled_bepinex and not installed)
    warnings: list[str] = []
    if not installed and not install_loader:
        warnings.append("bepinex_missing")
    files = tuple(scan.plugin_files) + (tuple(scan.loader_entries) if install_loader else ())
    return LocalImportPreview(
        archive_name=archive.name,
        package_id=package_id,
        name=name,
        version=version,
        plugin_guid=plugin_guid,
        files=files,
        skipped_runtime=scan.skipped_runtime,
        skipped_other=scan.skipped_other,
        bundled_bepinex=scan.bundled_bepinex,
        bepinex_installed=installed,
        install_bepinex=install_loader,
        bepinex_version=loader_version,
        warnings=tuple(warnings),
    )


def preview_local_zip(zip_path: str | Path, game_dir: str | Path) -> LocalImportPreview:
    return _inspect(Path(zip_path), Path(game_dir))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _mod_package(preview: LocalImportPreview) -> RegistryPackage:
    return RegistryPackage(
        id=preview.package_id,
        name=preview.name,
        authors=(),
        repository="",
        license="",
        display_name={"en": preview.name, "zh": preview.name},
        description={},
        release={},
        dependencies=(),
        install={},
        category="utility",
        tags=("local",),
    )


def _loader_package(version: str) -> RegistryPackage:
    return RegistryPackage(
        id=BEPINEX_LOADER_ID,
        name="BepInEx",
        authors=("BepInEx",),
        repository="BepInEx/BepInEx",
        license="LGPL-2.1",
        display_name={"en": "BepInEx", "zh": "BepInEx"},
        description={},
        release={},
        dependencies=(),
        install={"payload": [{"match": "**", "target": "{Gunwright}/"}]},
        category="loader",
        tags=("loader",),
        kind=MODLOADER_KIND,
        payload_rules=({"match": "**", "target": "{Gunwright}/"},),
    )


def _resolved(package: RegistryPackage, version: str, tag: str) -> ResolvedPackage:
    release = ReleaseInfo(
        id=0,
        tag=tag,
        version=Version.parse(version),
        prerelease=False,
        published_at="",
        assets=(),
    )
    return ResolvedPackage(package=package, release=release, dependency_ids=())


def bepinex_installed(game_dir: str | Path) -> bool:
    """Public wrapper used by the bundled-runtime bootstrap."""
    return _bepinex_installed(Path(game_dir))


def bundled_loader_package(archive: str | Path, work_dir: str | Path) -> tuple[PreparedPackage, ResolvedPackage, str]:
    """Prepare the bundled BepInEx archive as a regular modloader package."""
    archive_path = Path(archive).expanduser()
    scan = _scan_archive(archive_path)
    if not scan.loader_entries:
        raise InvalidArchiveError("bundled loader archive does not contain BepInEx runtime files")
    version = _loader_version(archive_path, scan.loader_entries) or BEPINEX_LOADER_VERSION_FALLBACK
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    files: list[PreparedFile] = []
    with zipfile.ZipFile(archive_path) as handle:
        for index, entry in enumerate(scan.loader_entries):
            staged = work / f"loader-{index}"
            _extract_member(handle, entry, staged)
            files.append(
                PreparedFile(
                    package_id=BEPINEX_LOADER_ID,
                    source=staged,
                    source_name=entry.archive_name,
                    target=entry.target,
                    sha256=_sha256(staged),
                )
            )
    resolved = _resolved(_loader_package(version), version, "local-bepinex")
    return PreparedPackage(resolved=resolved, files=files), resolved, version


def import_local_zip(service, zip_path: str | Path, game_dir: str | Path) -> dict[str, object]:
    """Install a local ZIP into ``game_dir`` using the regular installer."""
    root = Path(game_dir).expanduser()
    preview = _inspect(Path(zip_path), root)
    archive = Path(zip_path).expanduser()
    with tempfile.TemporaryDirectory(prefix="gw-import-") as directory:
        work_dir = Path(directory)
        handle = zipfile.ZipFile(archive)
        try:
            mod_files: list[PreparedFile] = []
            loader_files: list[PreparedFile] = []
            for index, entry in enumerate(preview.files):
                staged = work_dir / f"file-{index}"
                _extract_member(handle, entry, staged)
                prepared = PreparedFile(
                    package_id=preview.package_id if entry.kind == "plugin" else BEPINEX_LOADER_ID,
                    source=staged,
                    source_name=entry.archive_name,
                    target=entry.target,
                    sha256=_sha256(staged),
                )
                if entry.kind == "plugin":
                    mod_files.append(prepared)
                else:
                    loader_files.append(prepared)
        finally:
            handle.close()
        mod_resolved = _resolved(_mod_package(preview), preview.version, archive.stem or "local-zip")
        prepared_packages = [
            PreparedPackage(resolved=mod_resolved, files=mod_files),
        ]
        resolved_list = [mod_resolved]
        if preview.install_bepinex:
            loader_resolved = _resolved(
                _loader_package(preview.bepinex_version),
                preview.bepinex_version or BEPINEX_LOADER_VERSION_FALLBACK,
                "local-bepinex",
            )
            resolved_list.insert(0, loader_resolved)
            prepared_packages.insert(
                0,
                PreparedPackage(resolved=loader_resolved, files=loader_files),
            )
        plan = PreparedPlan(
            resolution=ResolutionPlan(
                root_id=preview.package_id,
                packages=tuple(resolved_list),
                roots=(preview.package_id, BEPINEX_LOADER_ID) if preview.install_bepinex else (preview.package_id,),
            ),
            packages=prepared_packages,
            work_dir=work_dir,
            install_directories={},
        )
        installer = service._installer_for(root)
        apply_warnings = installer.apply(plan, root)
    plugin_count = sum(1 for entry in preview.files if entry.kind == "plugin")
    return {
        "package_id": preview.package_id,
        "name": preview.name,
        "version": preview.version,
        "plugin_guid": preview.plugin_guid,
        "files": plugin_count,
        "loader_installed": preview.install_bepinex,
        "loader_version": preview.bepinex_version if preview.install_bepinex else "",
        "written": int(getattr(installer, "last_applied_files", 0)),
        "warnings": [*preview.warnings, *apply_warnings],
    }
