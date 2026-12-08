from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from .agent_cli import workspace_root
from .agent_tools import agent_rules, check_support, inspect_structures


def create_server(root: Path):
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    rules = agent_rules()
    server = FastMCP("Auto Support Generator", instructions=rules)
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    @server.tool(name="check_support", annotations=read_only, structured_output=True)
    def check(path: str, support_docx: str | None = None, strict_artifacts: bool = True) -> dict[str, Any]:
        """Check a run folder, manifest JSON or DOCX within the local workspace. Chemistry uses manifest snapshots."""
        return check_support(root, path, support_docx=support_docx, strict_artifacts=strict_artifacts)

    @server.tool(name="inspect_structures", annotations=read_only, structured_output=True)
    def structures(path: str, compound_numbers: list[str] | None = None,
                   manifest: str | None = None) -> dict[str, Any]:
        """Read embedded ChemDraw/ChemSketch structures in a DOCX. Use the matching manifest for SI compound numbers."""
        return inspect_structures(root, path, compound_numbers=compound_numbers, manifest=manifest)

    @server.resource("si://agent-rules", mime_type="text/markdown")
    def instructions() -> str:
        return rules

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="si-agent-mcp", description="Local stdio server for SI inspection.")
    parser.add_argument("--root", required=True, help="Allowed workspace directory for all reads.")
    args = parser.parse_args(argv)
    try:
        root = workspace_root(args.root)
        server = create_server(root)
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        parser.error('MCP dependency unavailable. Install with: python -m pip install -e ".[agent]"')
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
