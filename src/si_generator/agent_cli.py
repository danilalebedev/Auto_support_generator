from __future__ import annotations

import argparse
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
    parser = _Parser(prog="si-agent", description="Read-only Auto Support Generator tools. Results are JSON.")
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
    else:
        data = result("rules", [], instructions=agent_rules())
    print(json.dumps(data, indent=2))
    return {"failed": 1, "incomplete": 3}.get(data["status"], 0)


if __name__ == "__main__":
    raise SystemExit(main())
