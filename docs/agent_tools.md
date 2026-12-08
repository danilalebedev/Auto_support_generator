# Auto Support Generator Agent Tools

The local interface provides read-only SI and structure inspection. It runs from the Python installation of Auto Support Generator. Both commands use the same domain validators as Check and read DOCX packages directly, so these operations can run without Word, ChemDraw or MestReNova.

## Install

From the repository folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[agent]"
```

Installing with `-e .` is sufficient for the JSON CLI. The `agent` extra installs the official MCP Python SDK for the local server.

## JSON CLI

```powershell
.\.venv\Scripts\si-agent.exe --root "." check-support "examples/example_1/Reference_output.docx"
.\.venv\Scripts\si-agent.exe --root "." check-support "output/runs/<exact-run-folder>"
.\.venv\Scripts\si-agent.exe --root "." inspect-structures "examples/example_1/All_in_one_input.docx" --number 2a
.\.venv\Scripts\si-agent.exe --root "." rules
```

For `check-support`, pass the run folder, the manifest, or the DOCX. A DOCX with a same-name `.manifest.json` uses that manifest. For another DOCX paired with a manifest, use `check-support <manifest> --support-docx <file>`. The tool checks the package and uses the manifest snapshots for the analytical checks. A standalone DOCX can be checked for readability and unresolved placeholders. Its chemistry and manifest-dependent checks are reported as unavailable. Use `--no-strict-artifacts` when you only have the manifest and DOCX and want to skip checks of accompanying files.

`inspect-structures` reads ChemDraw and ChemSketch OLE structures and returns a formula, isomeric SMILES, and molar mass in g/mol. It accepts a Compound table, Scope, All-in-one DOCX, or generated SI. Table results identify the product number and the table, row, and cell. For an SI, `--manifest` supplies the mapping between compound numbers and bookmarks. Without that mapping, drawings are listed by location. Repeat `--number` to select compounds.

The JSON response includes `schema_version`, `status`, `issues`, and `issue_counts`. The check response also shows per-compound analytical coverage. Exit codes are `0` for passed or passed with warnings, `1` for a failed operation or a package error, `2` for invalid CLI arguments, and `3` for an incomplete result. A compound can have insufficient data for a particular check even when the overall command exits with `0`. Use the per-compound checks to report those gaps.

## Local MCP

Register a local stdio server with your MCP client using this command and arguments:

```text
Command: C:\path\to\Auto_support_generator\.venv\Scripts\si-agent-mcp.exe
Arguments: ["--root", "C:\\path\\to\\your\\SI-project"]
```

The server advertises `check_support` and `inspect_structures` with structured JSON results. Paths can be relative to `--root` or absolute within it. Choose a directory containing the inputs and output runs the agent should be able to read.

The [agent rules](../src/si_generator/resources/agent_rules.md) are sent as MCP server instructions, exposed as the `si://agent-rules` resource, and available through `si-agent rules`. Example task:

> Check the SI in the selected run folder. List compound-specific discrepancies with evidence from the report. Tell me which tests lack data. Inspect the archived compound table for the structures of the affected compounds.
