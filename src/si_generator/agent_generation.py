from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import dataclass
import json
from pathlib import Path
from threading import Lock
from typing import Any, Literal
from zipfile import is_zipfile

from .agent_preparation import _DOCUMENT_ERRORS, new_job_folder, separate_loadings_files
from .agent_tools import _docx_input, _workspace_input, check_support, error_result, result
from .domain.manifest import resolve_workspace_path
from .domain.requests import GenerateSIRequest
from .journal_profiles import journal_profile_defaults
from .runtime_diagnostics import issue_has_errors, preflight_generate_request
from .workflows.generate_si import run_generate_si


_GENERATION_LOCK = Lock()


@dataclass
class GenerationOptions:
    input_format: Literal["all_in_one", "separate", "series"] = "all_in_one"
    spectra_source: str | None = None
    cif_source: str | None = None
    journal_profile: str = "organic.default"
    si_template: str | None = None
    crystallography_template: str | None = None
    reaction_schema: str | None = None
    scope: str | None = None
    references: str | None = None
    mnova_profile_1h: str | None = None
    mnova_profile_13c: str | None = None
    extract_nmr: bool = True
    generate_structure_names: bool = False
    insert_spectra_as: Literal["png", "mnova", "none"] | None = None
    show_scope: bool = False
    scope_conditions: str = ""
    calculate_elemental_analysis: bool = False


def generate_support(
    root: Path, path: str, *, output_folder: str = "output/agent", options: GenerationOptions | None = None,
) -> dict[str, Any]:
    folder = None
    try:
        selected = options or GenerationOptions()
        request = _request(root, path, selected)
        folder = new_job_folder(root, output_folder, "generate_")
        request.output_path = folder / "support_information.docx"
        log_path = folder / "generation.log"
        with _GENERATION_LOCK, log_path.open("w", encoding="utf-8") as log, redirect_stdout(log):
            preflight = preflight_generate_request(request)
            if issue_has_errors(preflight):
                return _save_generation_report(folder, preflight, {"generation_log": str(log_path)}, generation_status="preflight_failed")
            state = run_generate_si(request)
        artifacts = {**state.get("artifacts", {}), "generation_log": str(log_path)}
        by_id = {key: compound.number for key, compound in state.get("compounds", {}).items()}
        issues = [*preflight, *[
            {**issue, "source": "generation", "compound_number": by_id.get(issue.get("compound_id"), "")}
            for issue in state.get("issues", [])
        ]]
        manifest_path = artifacts.get("manifest")
        if issue_has_errors(issues) or not manifest_path or state.get("status") in {"fail", "failed"}:
            if not issue_has_errors(issues):
                issues.append({"code": "SI_GENERATION_FAILED", "severity": "error",
                               "message": "Generation did not produce a complete SI package."})
            return _save_generation_report(folder, issues, artifacts, run_id=state.get("run_id"), generation_status="failed")

        checked = check_support(root, manifest_path)
        known = {(item.get("code"), item.get("compound_id"), item.get("message")) for item in issues}
        issues.extend(item for item in checked["issues"]
                      if (item.get("code"), item.get("compound_id"), item.get("message")) not in known)
        return _save_generation_report(
            folder, issues, artifacts, run_id=state.get("run_id"), generation_status=state.get("status"),
            check=checked, incomplete=checked["status"] == "incomplete",
        )
    except _DOCUMENT_ERRORS as exc:
        issue = {"code": "SI_GENERATION_FAILED", "severity": "error", "message": str(exc), "path": path}
        if folder:
            return _save_generation_report(
                folder, [issue], {"generation_log": str(folder / "generation.log")}, generation_status="failed",
            )
        return error_result("generate_support", issue["code"], issue["message"], path=path)


def _save_generation_report(
    folder: Path, issues: list[dict], artifacts: dict, *, incomplete: bool = False, **details: Any,
) -> dict[str, Any]:
    report_path = folder / "agent_generation_report.json"
    response = result("generate_support", issues, incomplete=incomplete, output_folder=str(folder),
                      artifacts={**artifacts, "agent_report": str(report_path)}, **details)
    report_path.write_text(json.dumps(response, indent=2, allow_nan=False), encoding="utf-8")
    return response


def _request(root: Path, path: str, options: GenerationOptions) -> GenerateSIRequest:
    if options.input_format not in {"all_in_one", "separate", "series"}:
        raise ValueError(f"Unknown input format: {options.input_format}")
    is_series = options.input_format == "series"
    document = _source(root, path) if is_series else _docx_input(root, path)
    if is_series and (document is None or not document.is_dir()):
        raise ValueError("Series input must be a folder.")
    if is_series and any((options.reaction_schema, options.scope, options.si_template, options.spectra_source, options.cif_source)):
        raise ValueError("For series input, place these files in each series subfolder.")
    template = _optional_file(root, options.si_template, ".docx")
    if options.input_format == "separate":
        schema, scope, template = separate_loadings_files(root, document, options.reaction_schema, options.scope, template)
    else:
        if options.reaction_schema is not None or options.scope is not None:
            raise ValueError("Provide separate Reaction schema and Scope only with separate input.")
        schema, scope = None, None
    defaults = journal_profile_defaults(options.journal_profile)
    return GenerateSIRequest(
        input_path=document, input_kind="word", output_path=root / "support_information.docx",
        workspace_root=root,
        unified_input_docx=document if options.input_format == "all_in_one" else None,
        series_folder=document if is_series else None,
        template_docx=template or defaults["template_docx"],
        loadings_schema_docx=schema, loadings_scope_docx=scope, generate_loadings=bool(schema and scope),
        spectra_source=_source(root, options.spectra_source),
        cif_source=_source(root, options.cif_source),
        crystallography_template_docx=_optional_file(root, options.crystallography_template, ".docx"),
        references_path=_optional_file(root, options.references),
        mnova_graphics_profile_1h=_optional_file(root, options.mnova_profile_1h, ".mngp") or defaults["mnova_graphics_profile_1h"],
        mnova_graphics_profile_13c=_optional_file(root, options.mnova_profile_13c, ".mngp") or defaults["mnova_graphics_profile_13c"],
        journal_profile_id=options.journal_profile,
        x_range_ppm_1h=defaults["x_range_ppm_1h"], x_range_ppm_13c=defaults["x_range_ppm_13c"],
        target_signal_height_fraction=defaults["target_signal_height_fraction"],
        no_extract_nmr=not options.extract_nmr,
        generate_structure_names=options.generate_structure_names,
        insert_spectra_as=options.insert_spectra_as or defaults["insert_spectra_as"],
        show_scope=options.show_scope, scope_conditions=options.scope_conditions,
        calculate_elemental_analysis=options.calculate_elemental_analysis,
    )


def _optional_file(root: Path, value: str | None, extension: str | None = None) -> Path | None:
    if value is None:
        return None
    path = _workspace_input(root, value)
    if not path.is_file() or (extension and path.suffix.lower() != extension):
        raise ValueError(f"Expected a {extension or 'local'} file: {path}")
    return path


def _source(root: Path, value: str | None) -> Path | None:
    if value is None:
        return None
    source = _workspace_input(root, value)
    if source.is_dir():
        _validate_source_tree(root, source)
    elif source.suffix.lower() != ".zip" or not is_zipfile(source):
        raise ValueError(f"Expected a local input folder or ZIP: {source}")
    return source


def _validate_source_tree(root: Path, source: Path) -> None:
    # Validate directory links before descending into an input tree.
    seen = set()
    pending = [source]
    while pending:
        directory = pending.pop()
        if directory in seen:
            continue
        seen.add(directory)
        pending.extend(path for child in directory.iterdir()
                       if (path := resolve_workspace_path(child, root)).is_dir())
