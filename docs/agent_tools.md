# Auto Support Generator Agent Tools

The local interface can prepare inputs, preview reagent loadings, generate Supporting Information, and inspect an existing SI. It uses the same procedure importer, loading calculator, generation workflow and validators as the desktop app. Preview and inspection do not require Word, ChemDraw or MestReNova. Generation uses the same external tools as the corresponding desktop workflow.

## Install

The Windows beta 1.3 installer includes `AutoSupportGeneratorAgent.exe`. No Python
or separate MCP install is needed. Register the installed executable as a local
stdio server with arguments `["--root", "C:\\path\\to\\your\\SI-project"]`.

```powershell
& "$env:LOCALAPPDATA\AutoSupportGenerator\AutoSupportGeneratorAgent.exe" --json --root "." rules
```

For a custom installation folder, use the absolute path to the executable
there. The `--root` path is the project folder, not necessarily the app folder.
Only that project's files are accessible through the agent tools. Use the GUI
for Patch and Add.

### Source installation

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

## From Method to SI

```powershell
.\.venv\Scripts\si-agent.exe --root "." prepare-templates "Method.docx" --variable 2d --product-number 3d
.\.venv\Scripts\si-agent.exe --root "." preview-loadings "examples/example_1/All_in_one_input.docx"
.\.venv\Scripts\si-agent.exe --root "." generate-support "examples/example_1/All_in_one_input.docx" --spectra-source "examples/example_1/Spectra_source" --show-scope
```

1. **Prepare templates** creates an editable All-in-one, separate Word inputs and a procedure review report. Repeat `--variable` in `Reagent_i` order and `--product-number` for each product. The output is a draft and returns `incomplete` (exit `3`). Open the generated files, resolve the report's ambiguities and provide actual structures, masses and analytical data.
2. **Preview loadings** reads the completed input. It reports the `Reagent_1` scale, reagent amounts and volumes, isolated product mass and calculated yield by compound. An incomplete row names the fields that could not be calculated. Use `--input-format separate` with a Compound table and the adjacent or explicitly supplied `--reaction-schema` and `--scope`. No source files are edited.
3. **Generate support** runs the existing pipeline and checks the written DOCX and manifest. Look for `artifacts.support_docx`, `artifacts.manifest`, `artifacts.agent_report`, and the nested `check` response. Both writing commands create a fresh subfolder under `--output-folder` (default `output/agent`). They preserve the original inputs and previous runs.

Use `--cif-source` for a CIF folder or ZIP, `--journal-profile` for a profile ID, and `--insert-spectra-as png|mnova|none` for the appendix. Use `--input-format series` with the folder of separate series. Run `generate-support --help` for all agent CLI options. Set `--no-extract-nmr` for a run using only available analytical data instead of processing raw spectra. Warnings and per-compound coverage are reported in both modes. Raw batch processing can take several minutes. Run one raw Mnova job at a time across GUI, CLI and MCP.

## Local MCP

For the source installation, register a local stdio server with this command and arguments:

```text
Command: C:\path\to\Auto_support_generator\.venv\Scripts\si-agent-mcp.exe
Arguments: ["--root", "C:\\path\\to\\your\\SI-project"]
```

The server advertises `check_support`, `inspect_structures`, `prepare_templates`, `preview_loadings`, and `generate_support` with structured JSON results. Paths can be relative to `--root` or absolute within it. Choose a directory containing the inputs and output runs the agent should be able to access.

Example arguments for `generate_support`:

```json
{
  "path": "examples/example_5/All_in_one_input.docx",
  "output_folder": "output/agent",
  "options": {
    "spectra_source": "examples/example_5/Spectra_source.zip",
    "insert_spectra_as": "png",
    "show_scope": true
  }
}
```

Set the MCP client's request timeout to cover the expected Mnova batch. Use the returned `output_folder` and `generation_log` to investigate an interrupted run.

By default, agent generation uses existing names and formula fallbacks. Request `--structure-names` or MCP `options.generate_structure_names: true` to generate nomenclature in a Windows desktop session with ChemDraw available. The optional scope drawing uses ChemDraw separately.

The [agent rules](../src/si_generator/resources/agent_rules.md) are sent as MCP server instructions, exposed as the `si://agent-rules` resource, and available through `si-agent rules`. Example task:

> Check the SI in the selected run folder. List compound-specific discrepancies with evidence from the report. Tell me which tests lack data. Inspect the archived compound table for the structures of the affected compounds.
