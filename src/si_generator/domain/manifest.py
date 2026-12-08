from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from .types import Issue


REQUIRED_TOP_LEVEL_KEYS = ("run_id", "order", "compounds")
REQUIRED_COMPOUND_KEYS = ("number", "docx_block_id")
UNRESOLVED_DOCX_PLACEHOLDERS = ("[[STRUCTURE:", "[[SPECTRUM_STRUCTURE:", "[[MNOVA:")
_DOTTED_ALIAS = re.compile(r"\{[a-zA-Z_]\w*(?:\.[a-zA-Z0-9_]\w*)+\}")


def load_manifest(path: str | Path) -> dict[str, Any]:
    manifest_path = Path(path)
    with manifest_path.open("r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict):
        raise ValueError(f"{manifest_path}: manifest root must be a JSON object.")
    return manifest


def check_manifest(
    manifest: dict[str, Any],
    *,
    manifest_path: str | Path | None = None,
    support_docx: str | Path | None = None,
    strict_artifacts: bool = True,
    workspace_root: Path | None = None,
) -> list[Issue]:
    issues: list[Issue] = []
    manifest_file = Path(manifest_path).resolve() if manifest_path else None
    base_dir = _manifest_base_dir(manifest, manifest_file, workspace_root)

    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in manifest:
            issues.append(_issue("MANIFEST_MISSING_KEY", "error", f"manifest is missing '{key}'."))

    order = manifest.get("order", [])
    compounds = manifest.get("compounds", {})
    if not isinstance(order, list):
        issues.append(_issue("MANIFEST_BAD_ORDER", "error", "manifest 'order' must be a list."))
        order = []
    if not isinstance(compounds, dict):
        issues.append(_issue("MANIFEST_BAD_COMPOUNDS", "error", "manifest 'compounds' must be an object."))
        compounds = {}

    issues.extend(_check_compound_entries(order, compounds))
    support_docx_path = resolve_support_docx(
        manifest, manifest_path=manifest_file, support_docx=support_docx, workspace_root=workspace_root,
    )
    issues.extend(check_support_document(support_docx_path))
    if support_docx_path and support_docx_path.is_file():
        issues.extend(_check_docx_bookmarks(manifest, support_docx_path))
    if strict_artifacts:
        issues.extend(_check_artifact_paths(manifest, base_dir, workspace_root, support_docx_path))

    return issues


def manifest_has_errors(issues: list[Issue]) -> bool:
    return any(issue.get("severity") == "error" for issue in issues)


def _check_compound_entries(order: list[Any], compounds: dict[str, Any]) -> list[Issue]:
    issues: list[Issue] = []
    seen_numbers: set[str] = set()
    seen_ids: set[str] = set()

    for item in order:
        compound_id = str(item)
        if compound_id in seen_ids:
            issues.append(_issue("MANIFEST_DUPLICATE_ID", "error", f"compound id '{compound_id}' appears more than once."))
        seen_ids.add(compound_id)

        compound = compounds.get(compound_id)
        if not isinstance(compound, dict):
            issues.append(
                _issue(
                    "MANIFEST_MISSING_COMPOUND",
                    "error",
                    f"compound id '{compound_id}' is listed in order but missing from compounds.",
                    compound_id=compound_id,
                )
            )
            continue

        stored_id = str(compound.get("id") or compound_id)
        if stored_id != compound_id:
            issues.append(
                _issue(
                    "MANIFEST_ID_MISMATCH",
                    "warning",
                    f"compound id '{compound_id}' has stored id '{stored_id}'.",
                    compound_id=compound_id,
                )
            )

        for key in REQUIRED_COMPOUND_KEYS:
            if not compound.get(key):
                issues.append(
                    _issue(
                        "MANIFEST_MISSING_COMPOUND_FIELD",
                        "error",
                        f"compound '{compound_id}' is missing '{key}'.",
                        compound_id=compound_id,
                    )
                )

        number = str(compound.get("number") or "").strip()
        if number:
            if number in seen_numbers:
                issues.append(
                    _issue(
                        "MANIFEST_DUPLICATE_NUMBER",
                        "error",
                        f"compound number '{number}' appears more than once.",
                        compound_id=compound_id,
                    )
                )
            seen_numbers.add(number)

    extra_ids = sorted(set(compounds) - {str(item) for item in order})
    for compound_id in extra_ids:
        issues.append(
            _issue(
                "MANIFEST_UNUSED_COMPOUND",
                "warning",
                f"compound id '{compound_id}' is present but not listed in order.",
                compound_id=compound_id,
            )
        )
    return issues


def resolve_support_docx(
    manifest: dict[str, Any], *, manifest_path: Path | None, support_docx: str | Path | None = None,
    workspace_root: Path | None = None,
) -> Path | None:
    base_dir = _manifest_base_dir(manifest, manifest_path, workspace_root)
    if support_docx:
        return _resolve_manifest_path(support_docx, base_dir, workspace_root)
    paths = _path_candidates(
        manifest.get("artifacts"), manifest.get("output_paths"), manifest.get("relative_paths"), key="support_docx",
    )
    if workspace_root is not None:
        paths.sort(key=Path.is_absolute)
    first = None
    for path in paths:
        try:
            resolved = _resolve_manifest_path(path, base_dir, workspace_root)
        except ValueError:
            continue
        if first is None:
            first = resolved
        if resolved.is_file():
            return resolved
    return first


def check_support_document(path: Path | None) -> list[Issue]:
    if not path:
        return [_issue("MANIFEST_MISSING_SUPPORT_DOCX", "error", "support DOCX path is missing from manifest artifacts.")]
    if path.is_file():
        return _check_unresolved_docx_placeholders(path)
    return [
        _issue(
            "MANIFEST_MISSING_SUPPORT_DOCX",
            "error",
            f"support DOCX does not exist: {path}",
            path=str(path),
        )
    ]


def _check_docx_bookmarks(manifest: dict[str, Any], support_docx: Path) -> list[Issue]:
    expected = _expected_docx_bookmarks(manifest)
    if not expected:
        return []
    try:
        actual = _read_docx_bookmarks(support_docx)
    except (OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        return [
            _issue(
                "DOCX_BOOKMARK_READ_ERROR",
                "error",
                f"could not read DOCX bookmarks from {support_docx}: {exc}",
                path=str(support_docx),
            )
        ]

    issues: list[Issue] = []
    for compound_id, bookmark in expected.items():
        if bookmark not in actual:
            issues.append(
                _issue(
                    "DOCX_MISSING_BOOKMARK",
                    "error",
                    f"bookmark '{bookmark}' for compound '{compound_id}' was not found in support DOCX.",
                    compound_id=compound_id,
                    path=str(support_docx),
                )
            )
    for bookmark in sorted(_unexpected_compound_bookmarks(actual, expected)):
        issues.append(
            _issue(
                "DOCX_UNEXPECTED_COMPOUND_BOOKMARK",
                "warning",
                f"compound bookmark '{bookmark}' was found in support DOCX but is not listed in manifest.",
                path=str(support_docx),
            )
        )
    return issues


def _check_unresolved_docx_placeholders(support_docx: Path) -> list[Issue]:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        root = ElementTree.fromstring(_read_docx_document_xml(support_docx))
        body = root.find(ns + "body")
        if root.tag != ns + "document" or body is None:
            raise ValueError("DOCX is missing its document body.")
    except (OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError, ValueError) as exc:
        return [
            _issue(
                "DOCX_READ_ERROR",
                "error",
                f"could not read support DOCX {support_docx}: {exc}",
                path=str(support_docx),
            )
        ]
    paragraphs = ["".join(node.text or "" for node in p.iter(ns + "t")) for p in body.iter(ns + "p")]
    placeholders = sorted({
        token for paragraph in paragraphs for token in UNRESOLVED_DOCX_PLACEHOLDERS if token in paragraph
    } | {alias for paragraph in paragraphs for alias in _DOTTED_ALIAS.findall(paragraph)})
    if not placeholders:
        return []
    return [
        _issue(
            "DOCX_UNRESOLVED_PLACEHOLDER",
            "error",
            "support DOCX still contains unresolved placeholders: " + ", ".join(placeholders),
            path=str(support_docx),
        )
    ]


def _expected_docx_bookmarks(manifest: dict[str, Any]) -> dict[str, str]:
    expected: dict[str, str] = {}
    for compound_id, compound in _mapping(manifest.get("compounds")).items():
        if isinstance(compound, dict) and compound.get("docx_bookmark"):
            expected[str(compound_id)] = str(compound["docx_bookmark"])
    return expected


def _read_docx_bookmarks(path: Path) -> set[str]:
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    xml = _read_docx_document_xml(path)
    root = ElementTree.fromstring(xml)
    return {
        str(element.attrib.get(namespace + "name"))
        for element in root.iter(namespace + "bookmarkStart")
        if element.attrib.get(namespace + "name")
    }


def _read_docx_document_xml(path: Path) -> bytes:
    with zipfile.ZipFile(path) as archive:
        return archive.read("word/document.xml")


def _unexpected_compound_bookmarks(actual: set[str], expected: dict[str, str]) -> set[str]:
    expected_bookmarks = set(expected.values())
    return {bookmark for bookmark in actual if bookmark.startswith("asig_compound_") and bookmark not in expected_bookmarks}


def _check_artifact_paths(
    manifest: dict[str, Any], base_dir: Path, workspace_root: Path | None, support_docx: Path | None,
) -> list[Issue]:
    issues: list[Issue] = []
    artifact_paths = _combined_artifact_paths(manifest)
    if support_docx:
        artifact_paths["support_docx"] = str(support_docx)
    for compound_id, compound in _mapping(manifest.get("compounds")).items():
        if isinstance(compound, dict):
            compound_artifacts = dict(_mapping(compound.get("artifacts")))
            compound_artifacts.update(_mapping(compound.get("relative_artifacts")))
            for key, path in compound_artifacts.items():
                artifact_paths[f"{compound_id}.{key}"] = path

    for key, path in artifact_paths.items():
        if not path:
            continue
        if not isinstance(path, str):
            issues.append(_issue("MANIFEST_BAD_ARTIFACT_PATH", "warning", f"artifact '{key}' must have a string path."))
            continue
        try:
            resolved = _resolve_manifest_path(path, base_dir, workspace_root)
        except ValueError:
            issues.append(_issue("MANIFEST_ARTIFACT_OUTSIDE_WORKSPACE", "warning",
                                 f"artifact '{key}' could not be checked within the configured workspace.", path=path))
            continue
        if not resolved.exists():
            severity = "error" if key == "support_docx" else "warning"
            issues.append(
                _issue(
                    "MANIFEST_MISSING_ARTIFACT",
                    severity,
                    f"artifact '{key}' does not exist: {resolved}",
                    path=str(resolved),
                )
            )
    return issues


def _combined_artifact_paths(manifest: dict[str, Any]) -> dict[str, Any]:
    artifact_paths = dict(_mapping(manifest.get("artifacts")))
    artifact_paths.update(_mapping(manifest.get("output_paths")))
    artifact_paths.update(_mapping(manifest.get("relative_paths")))
    return artifact_paths


def _mapping(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _path_candidates(*sources: Any, key: str) -> list[Path]:
    candidates: list[Path] = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        value = source.get(key)
        if isinstance(value, str) and value:
            candidates.append(Path(value))
    return candidates


def _resolve_manifest_path(path: str | Path, base_dir: Path, workspace_root: Path | None = None) -> Path:
    resolved = Path(path)
    if not resolved.is_absolute():
        resolved = base_dir / resolved
    return resolve_workspace_path(resolved, workspace_root) if workspace_root else resolved.resolve()


def resolve_workspace_path(path: Path, root: Path) -> Path:
    absolute = Path(os.path.abspath(path))
    if not absolute.is_relative_to(root):
        raise ValueError(f"Path is outside the configured workspace: {path}")
    resolved = absolute.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"Path is outside the configured workspace: {path}")
    return resolved


def _manifest_base_dir(manifest: dict[str, Any], manifest_path: Path | None, workspace_root: Path | None) -> Path:
    if manifest_path and manifest_path.parent.name.lower() == "docx":
        return manifest_path.resolve().parent.parent
    if workspace_root:
        return manifest_path.parent if manifest_path else workspace_root
    for source in (manifest.get("artifacts", {}), manifest.get("output_paths", {})):
        if not isinstance(source, dict):
            continue
        value = source.get("output_root")
        if not value:
            continue
        path = Path(value)
        if path.is_absolute() and path.exists():
            return path.resolve()

    if not manifest_path:
        return Path.cwd()
    parent = manifest_path.parent
    if parent.name.lower() == "docx" and parent.parent != parent:
        return parent.parent.resolve()
    return parent.resolve()


def _issue(code: str, severity: str, message: str, *, compound_id: str = "", path: str = "") -> Issue:
    issue: Issue = {"code": code, "severity": severity, "message": message}
    if compound_id:
        issue["compound_id"] = compound_id
    if path:
        issue["path"] = path
    return issue
