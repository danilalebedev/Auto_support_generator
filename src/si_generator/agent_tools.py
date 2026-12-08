from __future__ import annotations

import zipfile
from importlib.resources import files
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from .agent_structures import inspect_docx_structures
from .domain.bookmarks import bookmark_name_for_block_id
from .domain.issues import count_issues
from .domain.manifest import (
    check_manifest,
    check_support_document,
    load_manifest,
    resolve_support_docx,
    resolve_workspace_path,
)
from .domain.support_check import check_saved_analytics


_INPUT_ERRORS = (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile, ElementTree.ParseError)


def agent_rules() -> str:
    return files("si_generator").joinpath("resources", "agent_rules.md").read_text(encoding="utf-8")


def result(tool: str, issues: list[dict], *, incomplete: bool = False, **data: Any) -> dict[str, Any]:
    counts = count_issues(issues)
    if counts["error"]:
        status = "failed"
    elif incomplete:
        status = "incomplete"
    else:
        status = "passed_with_warnings" if counts["warning"] else "passed"
    return {"schema_version": 1, "tool": tool, "status": status, "issues": issues, "issue_counts": counts, **data}


def error_result(tool: str, code: str, message: str, *, path: str = "") -> dict[str, Any]:
    return result(tool, [{"code": code, "severity": "error", "message": message, "path": path}])


def check_support(
    root: Path, path: str, *, support_docx: str | None = None, strict_artifacts: bool = True,
) -> dict[str, Any]:
    """Audit the file package and run the existing validators on saved analytics."""
    try:
        source = _workspace_input(root, path)
        override = _docx_input(root, support_docx) if support_docx is not None else None
        if source.is_file() and source.suffix.lower() == ".docx":
            if override is not None:
                raise ValueError("A DOCX override requires a run folder or a manifest as the main input.")
            sidecar = resolve_workspace_path(source.with_suffix(".manifest.json"), root)
            if sidecar.is_file():
                manifest_path = sidecar
                override = source
            else:
                return result(
                    "check_support", [
                        *check_support_document(source),
                        {"code": "MANIFEST_NOT_PROVIDED", "severity": "info",
                         "message": "Provide the matching manifest for analytical, bookmark and artifact checks.",
                         "path": str(source)},
                    ], incomplete=True,
                    support_docx=str(source), manifest=None, compounds=[],
                    coverage={"document": True, "manifest": False, "artifact_paths": False,
                              "analytical_source": None, "docx_analytical_text": False},
                )
        else:
            manifest_path = _manifest_input(root, source)

        manifest = load_manifest(manifest_path)
        document = resolve_support_docx(manifest, manifest_path=manifest_path, support_docx=override, workspace_root=root)
        integrity = check_manifest(
            manifest, manifest_path=manifest_path, support_docx=override,
            strict_artifacts=strict_artifacts, workspace_root=root,
        )
        analytical, coverage = check_saved_analytics(manifest)
        numbers = {row["id"]: row["number"] for row in coverage}
        issues = [
            {**issue, "source": kind,
             "compound_number": numbers.get(issue.get("compound_id", ""), ""),
             "path": issue.get("path") or str(manifest_path)}
            for kind, group in (("package", integrity), ("manifest_snapshot", analytical))
            for issue in group
        ]
        return result(
            "check_support", issues, incomplete=not any(row["has_snapshot"] for row in coverage),
            docx_override=override is not None, support_docx=str(document) if document else None,
            manifest=str(manifest_path), compounds=coverage,
            coverage={"document": bool(document and document.is_file()), "manifest": True,
                      "artifact_paths": strict_artifacts, "analytical_source": "manifest_snapshot",
                      "docx_analytical_text": False},
        )
    except _INPUT_ERRORS as exc:
        return error_result("check_support", "CHECK_INPUT_ERROR", str(exc), path=path)


def inspect_structures(
    root: Path, path: str, *, compound_numbers: list[str] | None = None, manifest: str | None = None,
) -> dict[str, Any]:
    """Read embedded structures from a compound table, Scope, all-in-one input or SI."""
    try:
        document = _docx_input(root, path)
        if manifest is not None:
            manifest_path = _manifest_input(root, _workspace_input(root, manifest))
        else:
            sidecar = resolve_workspace_path(document.with_suffix(".manifest.json"), root)
            manifest_path = sidecar if sidecar.is_file() else None
        bookmark_numbers = {}
        if manifest_path:
            entries = load_manifest(manifest_path).get("compounds", {})
            if not isinstance(entries, dict):
                raise ValueError("Manifest compounds must be an object.")
            for compound_id, entry in entries.items():
                if isinstance(entry, dict) and entry.get("number"):
                    bookmark = entry.get("docx_bookmark") or bookmark_name_for_block_id(f"compound:{compound_id}")
                    if bookmark in bookmark_numbers:
                        raise ValueError(f"Ambiguous compound bookmark in manifest: {bookmark}")
                    bookmark_numbers[bookmark] = str(entry["number"])

        wanted = {number.strip() for number in compound_numbers or [] if number.strip()}
        records, issues = inspect_docx_structures(document, wanted, bookmark_numbers)
        if not records and not issues:
            issues.append({"code": "STRUCTURES_NOT_FOUND", "severity": "warning",
                           "message": "No supported structure locations were found.", "path": str(document)})
        if any(record["status"] == "extracted" and not record["compound_number"] for record in records):
            issues.append({"code": "STRUCTURE_NUMBER_UNVERIFIED", "severity": "warning", "path": str(document),
                           "message": "Some drawings have no verified compound number. Use their locations or the matching manifest."})
        return result(
            "inspect_structures", issues,
            incomplete=not any(record["status"] == "extracted" for record in records),
            document=str(document), manifest=str(manifest_path) if manifest_path else None, structures=records,
        )
    except _INPUT_ERRORS as exc:
        return error_result("inspect_structures", "STRUCTURE_INPUT_ERROR", str(exc), path=path)


def _workspace_input(root: Path, text: str) -> Path:
    if not text.strip():
        raise ValueError("An input path is required.")
    return resolve_workspace_path(root / text, root)


def _docx_input(root: Path, text: str) -> Path:
    path = _workspace_input(root, text)
    if path.suffix.lower() != ".docx" or not path.is_file():
        raise ValueError(f"A readable DOCX file is required: {path}")
    return path


def _manifest_input(root: Path, source: Path) -> Path:
    if source.is_file() and source.suffix.lower() == ".json":
        return source
    if not source.is_dir():
        raise ValueError(f"Expected a run folder, DOCX or manifest JSON file: {source}")
    docx_dir = resolve_workspace_path(source / "docx", root)
    candidates = sorted({
        resolved
        for directory in (source, docx_dir)
        for path in directory.glob("*.manifest.json")
        if (resolved := resolve_workspace_path(path, root)).is_file()
    })
    if len(candidates) != 1:
        documents = ", ".join(str(path) for path in candidates)
        if documents:
            raise ValueError(f"More than one manifest was found. Choose a file explicitly: {documents}")
        raise ValueError(f"No manifest was found in {source} or its docx subfolder. Choose the exact run folder or DOCX.")
    return candidates[0]
