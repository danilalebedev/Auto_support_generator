"""Exercise an installed Windows MCP executable against the shipped examples."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
from datetime import timedelta
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


EXPECTED_TOOLS = {"check_support", "inspect_structures", "prepare_templates", "preview_loadings", "generate_support"}
OK = {"passed", "passed_with_warnings"}


def verify_output(payload, compounds, *, crystallography=False, two_dimensional=False):
    assert payload["status"] in OK, payload
    assert payload["check"]["status"] in OK, payload["check"]
    artifacts = payload["artifacts"]
    docx = Path(artifacts["support_docx"])
    manifest = json.loads(Path(artifacts["manifest"]).read_text(encoding="utf-8"))
    assert len(manifest["order"]) == compounds, manifest["order"]
    with ZipFile(docx) as archive:
        assert any(name.startswith("word/embeddings/") for name in archive.namelist())
        xml = archive.read("word/document.xml")
        for marker in (b"[[STRUCTURE:", b"[[SPECTRUM_STRUCTURE:", b"[[MNOVA:"):
            assert marker not in xml
        if crystallography:
            assert b"X-ray crystallography" in xml
            assert Path(artifacts["crystallography_input_dir"]).is_dir()
        if two_dimensional:
            assert b"HSQC" in xml and b"HMBC" in xml
    with ZipFile(artifacts["processed_spectra_zip"]) as archive:
        names = archive.namelist()
        assert any(name.endswith(".mnova") for name in names)
        assert any(name.endswith(".png") for name in names)
        if two_dimensional:
            assert any("HSQC" in name and name.endswith(".mnova") for name in names)
            assert any("HMBC" in name and name.endswith(".png") for name in names)
    if "scope_graphic" in artifacts:
        assert Path(artifacts["scope_graphic"]).is_file()
    return docx


async def check_mcp(exe: Path, root: Path, report: Path, scenarios: list[str]):
    (root / "qa").mkdir(exist_ok=True)
    method_path = root / "qa" / "Method.docx"
    method = Document()
    method.add_paragraph("To substrate 1a (100 mg, 1.0 mmol) in MeCN (5 mL) was added reagent B (2.0 mmol).")
    method.save(method_path)
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {"PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"}}
    params = StdioServerParameters(command=str(exe), args=["--root", str(root)], env=env, cwd=str(root))
    result = {}

    def save(name, value):
        result[name] = value
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"{name}: {value.get('status', 'ok') if isinstance(value, dict) else value}", flush=True)

    with report.with_suffix(".stderr.log").open("w", encoding="utf-8") as stderr:
        async with stdio_client(params, errlog=stderr) as (reader, writer):
            async with ClientSession(reader, writer, read_timeout_seconds=timedelta(minutes=30)) as session:
                await session.initialize()
                tools = {tool.name for tool in (await session.list_tools()).tools}
                assert tools == EXPECTED_TOOLS, tools
                save("tools", sorted(tools))
                rules = await session.read_resource("si://agent-rules")
                assert rules.contents and "check_support" in str(rules.contents[0])

                async def call(name, arguments):
                    response = await session.call_tool(name, arguments)
                    assert not response.isError and response.structuredContent, response
                    return response.structuredContent

                path = "examples/example_1/All_in_one_input.docx"
                inspected = await call("inspect_structures", {"path": path, "compound_numbers": ["2a"]})
                assert inspected["status"] in OK, inspected
                assert "smiles" in json.dumps(inspected)
                save("inspect_structures", inspected)
                preview = await call("preview_loadings", {"path": path})
                assert preview["status"] in OK and "yield_percent" in json.dumps(preview), preview
                save("preview_loadings", preview)
                prepared = await call("prepare_templates", {"path": "qa/Method.docx",
                                      "output_folder": "qa", "product_numbers": ["2a"], "variable_names": ["substrate 1a"]})
                assert prepared["status"] == "incomplete", prepared
                assert list((root / "qa").glob("**/All_in_one_input.docx"))
                save("prepare_templates", prepared)
                denied = await call("check_support", {"path": str(root.parent / "outside.docx")})
                assert denied["status"] == "failed"
                save("path_outside_root", denied["issue_counts"])

                for scenario in scenarios:
                    number = scenario.removeprefix("example_")
                    folder = f"examples/{scenario}"
                    options = {
                        "spectra_source": f"{folder}/Spectra_source" + (".zip" if number in {"4", "5"} else ""),
                        "show_scope": True,
                        "generate_structure_names": True,
                        "insert_spectra_as": "png",
                    }
                    if number == "4":
                        options["cif_source"] = f"{folder}/CIF_source"
                    payload = await call("generate_support", {
                        "path": f"{folder}/All_in_one_input.docx", "output_folder": "qa", "options": options,
                    })
                    save(f"{scenario}_generate", payload)
                    docx = verify_output(payload, {"1": 4, "4": 28, "5": 5}[number],
                                         crystallography=number == "4", two_dimensional=number == "5")
                    checked = await call("check_support", {"path": str(docx)})
                    assert checked["status"] in OK, checked
                    save(f"{scenario}_check", checked)

    cli = subprocess.run([str(exe), "--json", "--root", str(root), "rules"], cwd=root, env=env,
                         capture_output=True, check=True, encoding="utf-8", timeout=120)
    assert "check_support" in json.dumps(json.loads(cli.stdout))
    save("json_cli", "passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("install_folder", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--example", action="append", choices=("example_1", "example_4", "example_5"))
    args = parser.parse_args()
    root = args.install_folder.resolve()
    asyncio.run(check_mcp(root / "AutoSupportGeneratorAgent.exe", root, args.report.resolve(),
                          args.example or ["example_4", "example_5"]))


if __name__ == "__main__":
    main()
