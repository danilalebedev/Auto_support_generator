from __future__ import annotations

import argparse
from dataclasses import fields
import json
from pathlib import Path

from .agent_tools import agent_rules, check_support, error_result, inspect_structures, result


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def workspace_root(value: str) -> Path:
    root = Path(value).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Workspace must be a directory: {root}")
    return root


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="si-agent", description="Prepare, generate and inspect Supporting Information. Results are JSON.")
    parser.add_argument("--root", default=".", help="Allowed workspace directory (default: current directory).")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check-support", help="Check a run folder, manifest JSON, or standalone DOCX.")
    check.add_argument("path")
    check.add_argument("--support-docx")
    check.add_argument("--no-strict-artifacts", action="store_true")
    structures = commands.add_parser("inspect-structures", help="Read embedded compound structures from DOCX.")
    structures.add_argument("path")
    structures.add_argument("--number", action="append", help="Restrict to a compound number. Repeat as needed.")
    structures.add_argument("--manifest", help="Optional matching SI manifest to identify bookmarked structures.")
    prepare = commands.add_parser("prepare-templates", help="Create an editable All-in-one package from a method DOCX.")
    prepare.add_argument("path")
    prepare.add_argument("--output-folder", default="output/agent")
    prepare.add_argument("--variable", action="append", help="Variable reagent name or number. Repeat in Reagent_i order.")
    prepare.add_argument("--product-number", action="append", help="Product number. Repeat as needed.")
    prepare.add_argument("--inventory", help="Optional custom reagent inventory CSV.")
    preview = commands.add_parser("preview-loadings", help="Calculate loadings and yields before generating SI.")
    generate = commands.add_parser("generate-support", help="Generate a fresh SI and check the resulting package.")
    for command in (preview, generate):
        command.add_argument("path")
        command.add_argument("--input-format", default="all_in_one",
                             choices=("all_in_one", "separate", "series") if command is generate else ("all_in_one", "separate"))
        command.add_argument("--reaction-schema")
        command.add_argument("--scope")
        command.add_argument("--si-template")
    generate.add_argument("--output-folder", default="output/agent")
    generate.add_argument("--spectra-source")
    generate.add_argument("--cif-source")
    generate.add_argument("--journal-profile", default="organic.default")
    generate.add_argument("--crystallography-template")
    generate.add_argument("--references")
    generate.add_argument("--mnova-profile-1h")
    generate.add_argument("--mnova-profile-13c")
    generate.add_argument("--no-extract-nmr", action="store_false", dest="extract_nmr")
    generate.add_argument("--structure-names", action="store_true", dest="generate_structure_names",
                          help="Launch ChemDraw to generate nomenclature for unnamed structures.")
    generate.add_argument("--insert-spectra-as", choices=("png", "mnova", "none"))
    generate.add_argument("--show-scope", action="store_true")
    generate.add_argument("--scope-conditions", default="")
    generate.add_argument("--calculate-elemental-analysis", action="store_true")
    commands.add_parser("rules", help="Return instructions for agents.")
    try:
        args = parser.parse_args(argv)
        root = workspace_root(args.root)
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps(error_result("cli", "INVALID_ARGUMENT", str(exc))))
        return 2
    if args.command == "check-support":
        data = check_support(root, args.path, support_docx=args.support_docx,
                             strict_artifacts=not args.no_strict_artifacts)
    elif args.command == "inspect-structures":
        data = inspect_structures(root, args.path, compound_numbers=args.number, manifest=args.manifest)
    elif args.command == "prepare-templates":
        from .agent_preparation import prepare_templates
        data = prepare_templates(root, args.path, output_folder=args.output_folder,
                                 variable_names=args.variable, product_numbers=args.product_number, inventory=args.inventory)
    elif args.command == "preview-loadings":
        from .agent_preparation import preview_loadings
        data = preview_loadings(root, args.path, input_format=args.input_format, reaction_schema=args.reaction_schema,
                                scope=args.scope, si_template=args.si_template)
    elif args.command == "generate-support":
        from .agent_generation import GenerationOptions, generate_support
        options = GenerationOptions(**{field.name: getattr(args, field.name) for field in fields(GenerationOptions)})
        data = generate_support(root, args.path, output_folder=args.output_folder, options=options)
    else:
        data = result("rules", [], instructions=agent_rules())
    print(json.dumps(data, indent=2))
    return {"failed": 1, "incomplete": 3}.get(data["status"], 0)


if __name__ == "__main__":
    raise SystemExit(main())
