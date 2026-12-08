from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any, Literal

from .agent_cli import workspace_root
from .agent_tools import agent_rules, check_support, inspect_structures
from .agent_generation import GenerationOptions, generate_support
from .agent_preparation import prepare_templates, preview_loadings


def create_server(root: Path):
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    rules = agent_rules()
    server = FastMCP("Auto Support Generator", instructions=rules)
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
    creates_files = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)

    @server.tool(name="check_support", annotations=read_only, structured_output=True)
    def check(path: str, support_docx: str | None = None, strict_artifacts: bool = True) -> dict[str, Any]:
        """Check a run folder, manifest JSON or DOCX within the local workspace. Chemistry uses manifest snapshots."""
        return check_support(root, path, support_docx=support_docx, strict_artifacts=strict_artifacts)

    @server.tool(name="inspect_structures", annotations=read_only, structured_output=True)
    def structures(path: str, compound_numbers: list[str] | None = None,
                   manifest: str | None = None) -> dict[str, Any]:
        """Read embedded ChemDraw/ChemSketch structures in a DOCX. Use the matching manifest for SI compound numbers."""
        return inspect_structures(root, path, compound_numbers=compound_numbers, manifest=manifest)

    @server.tool(name="prepare_templates", annotations=creates_files, structured_output=True)
    def prepare(
        path: str, output_folder: str = "output/agent", variable_names: list[str] | None = None,
        product_numbers: list[str] | None = None, inventory: str | None = None,
    ) -> dict[str, Any]:
        """Create draft All-in-one and separate Word files from one method DOCX. Review and complete the draft."""
        return prepare_templates(root, path, output_folder=output_folder, variable_names=variable_names,
                                 product_numbers=product_numbers, inventory=inventory)

    @server.tool(name="preview_loadings", annotations=read_only, structured_output=True)
    def preview(
        path: str, input_format: Literal["all_in_one", "separate"] = "all_in_one",
        reaction_schema: str | None = None, scope: str | None = None, si_template: str | None = None,
    ) -> dict[str, Any]:
        """Return calculated reagent loadings, product yield and missing fields. Does not launch Mnova."""
        return preview_loadings(root, path, input_format=input_format, reaction_schema=reaction_schema,
                                scope=scope, si_template=si_template)

    @server.tool(name="generate_support", annotations=creates_files, structured_output=True)
    async def generate(
        path: str, output_folder: str = "output/agent", options: GenerationOptions | None = None,
    ) -> dict[str, Any]:
        """Generate a fresh SI in the workspace and check the output. Raw spectra may take several minutes in Mnova."""
        return await asyncio.to_thread(generate_support, root, path, output_folder=output_folder, options=options)

    @server.resource("si://agent-rules", mime_type="text/markdown")
    def instructions() -> str:
        return rules

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="si-agent-mcp", description="Local stdio server for SI workflows.")
    parser.add_argument("--root", required=True, help="Workspace directory for project inputs and outputs.")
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
