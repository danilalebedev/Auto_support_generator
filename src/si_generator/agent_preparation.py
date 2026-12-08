from __future__ import annotations

from dataclasses import fields
import json
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import Any

from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError

from .agent_tools import _INPUT_ERRORS, _docx_input, _workspace_input, error_result, result
from .domain.loadings_workflow import discover_loadings_workflow
from .domain.compound import Compound
from .domain.manifest import resolve_workspace_path
from .domain.requests import GenerateSIRequest
from .graph.compound_store import make_compound_store
from .graph.nodes.loadings import calculate_loadings_node
from .procedure_import import generate_procedure_inputs, read_procedure_text
from .unified_word_input import materialize_unified_input
from .word_input import read_word_compounds


_DOCUMENT_ERRORS = (*_INPUT_ERRORS, PackageNotFoundError, XMLSyntaxError)


def new_job_folder(root: Path, output_folder: str, prefix: str) -> Path:
    base = _workspace_input(root, output_folder)
    base.mkdir(parents=True, exist_ok=True)
    return Path(mkdtemp(prefix=prefix, dir=base))


def prepare_templates(
    root: Path, path: str, *, output_folder: str = "output/agent",
    variable_names: list[str] | None = None, product_numbers: list[str] | None = None,
    inventory: str | None = None,
) -> dict[str, Any]:
    folder = None
    try:
        source = _docx_input(root, path)
        inventory_path = _workspace_input(root, inventory) if inventory is not None else None
        if inventory_path is not None and (not inventory_path.is_file() or inventory_path.suffix.lower() != ".csv"):
            raise ValueError(f"A reagent inventory CSV is required: {inventory_path}")
        numbers = [number.strip() for number in product_numbers or [] if number.strip()]
        if len({number.casefold() for number in numbers}) != len(numbers):
            raise ValueError("Product numbers must be unique.")
        text = read_procedure_text(source)
        if not text.strip():
            raise ValueError("The method DOCX contains no procedure text.")
        folder = new_job_folder(root, output_folder, "templates_")
        generated = generate_procedure_inputs(
            text, folder, variable_names=[name.strip() for name in variable_names or [] if name.strip()],
            product_numbers=numbers, inventory_path=inventory_path, source_method=source,
        )
        report = json.loads(generated.report.read_text(encoding="utf-8"))
        issues = [{
            "code": "PROCEDURE_REVIEW_REQUIRED", "severity": "warning",
            "message": item["issue"], "path": str(source),
            **{key: item[key] for key in ("chemical", "alias", "field") if key in item},
        } for item in report["unresolved"]]
        artifacts = {field.name: str(getattr(generated, field.name)) for field in fields(generated)}
        return result(
            "prepare_templates", issues, incomplete=True, output_folder=str(folder), artifacts=artifacts,
            requires_user_confirmation=True, product_numbers=numbers,
            reference_chemical=report["reference_chemical"], reference_amount_mmol=report["reference_amount_mmol"],
        )
    except _DOCUMENT_ERRORS as exc:
        response = error_result("prepare_templates", "PREPARE_TEMPLATES_FAILED", str(exc), path=path)
        if folder:
            response["output_folder"] = str(folder)
        return response


def separate_loadings_files(
    root: Path, document: Path, reaction_schema: str | None, scope: str | None,
    si_template: Path | None,
) -> tuple[Path | None, Path | None, Path | None]:
    if (reaction_schema is None) != (scope is None):
        raise ValueError("Provide both Reaction schema and Scope.")
    if reaction_schema is None:
        workflow = discover_loadings_workflow(document.parent)
        if workflow:
            template = si_template or workflow.template_docx
            return (resolve_workspace_path(workflow.schema_docx, root),
                    resolve_workspace_path(workflow.scope_docx, root),
                    resolve_workspace_path(template, root) if template else None)
        return None, None, si_template
    return _docx_input(root, reaction_schema), _docx_input(root, scope), si_template


def preview_loadings(
    root: Path, path: str, *, input_format: str = "all_in_one",
    reaction_schema: str | None = None, scope: str | None = None, si_template: str | None = None,
) -> dict[str, Any]:
    try:
        document = _docx_input(root, path)
        template = _docx_input(root, si_template) if si_template is not None else None
        with TemporaryDirectory(prefix="auto_si_preview_") as staging:
            if input_format == "all_in_one":
                if reaction_schema is not None or scope is not None:
                    raise ValueError("Use the embedded Reaction schema and Scope for an all-in-one input.")
                bundle = materialize_unified_input(document, Path(staging) / "input")
                table, schema, scope_path = bundle.compound_table, bundle.reaction_schema, bundle.scope
                template = bundle.si_template or template
            elif input_format == "separate":
                table = document
                schema, scope_path, template = separate_loadings_files(root, document, reaction_schema, scope, template)
            else:
                raise ValueError("Input format must be all_in_one or separate.")
            if not (schema and scope_path):
                raise ValueError("Reaction schema and Scope are required to preview loadings.")
            compounds = read_word_compounds(table, generate_structure_names=False)
            numbers = [compound.number for compound in compounds]
            if not numbers or len(set(numbers)) != len(numbers):
                raise ValueError("Compound table must contain rows with unique compound numbers.")
            store, order = make_compound_store(compounds)
            request = GenerateSIRequest(
                input_path=table, input_kind="word", output_path=Path(staging) / "unused.docx",
                loadings_schema_docx=schema, loadings_scope_docx=scope_path, template_docx=template,
                workspace_root=root, generate_structure_names=False,
                unified_input_docx=document if input_format == "all_in_one" else None,
            )
            calculated = calculate_loadings_node({
                "request": request, "compounds": store, "order": order,
                "generation_config": {"generate_loadings": True},
            })
            issues = [{**issue, "compound_number": store[issue["compound_id"]].number}
                      if issue.get("compound_id") in store else dict(issue)
                      for issue in calculated.get("issues", [])]
            records = [_loading_preview(compound, issues) for compound in compounds]
            return result(
                "preview_loadings", issues, incomplete=any(row["status"] != "calculated" for row in records),
                source=str(document), input_format=input_format, compounds=records,
                sources=(
                    {"compound_table": str(table), "reaction_schema": str(schema), "scope": str(scope_path)}
                    if input_format == "separate" else
                    {"all_in_one": str(document), "sections": ["COMPOUND TABLE", "REACTION SCHEMA", "SCOPE"]}
                ),
            )
    except _DOCUMENT_ERRORS as exc:
        return error_result("preview_loadings", "LOADINGS_PREVIEW_FAILED", str(exc), path=path)


def _loading_preview(compound: Compound, issues: list[dict]) -> dict[str, Any]:
    reaction = compound.reaction
    prepared = reaction.get("source") == "loadings_workflow"
    product = reaction.get("product", {}) if prepared else {}
    missing: list[str] = []
    if not prepared:
        missing.append("reaction_scale")
    elif "yield_percent" not in product:
        missing.append("product.yield_percent")
    for reagent in reaction.get("reagents", []) if prepared else []:
        alias = reagent["alias"]
        if alias.casefold().startswith("solvent_") or (
            reagent.get("concentration_M") is not None and reagent.get("equivalents") is None
        ):
            required = ("volume_mL",)
        else:
            required = ("mmol", "mass_mg") if reagent.get("concentration_M") is None else ("mmol", "volume_mL")
        missing.extend(f"{alias}.{field}" for field in required if field not in reagent)
    if missing and prepared:
        issues.append({
            "code": "LOADINGS_VALUES_MISSING", "severity": "warning",
            "compound_id": compound.id, "compound_number": compound.number,
            "message": "Missing calculated values: " + ", ".join(missing),
        })
    return {
        "compound_number": compound.number, "status": "incomplete" if missing else "calculated",
        "missing": missing, "target_mmol": reaction.get("target_mmol") if prepared else None,
        "limiting_reagent": reaction.get("limiting_reagent") if prepared else None,
        "reagents": reaction.get("reagents", []) if prepared else [], "product": product,
        "yield_text": compound.yield_text if prepared else "",
    }
