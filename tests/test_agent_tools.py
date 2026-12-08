from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

from docx import Document
import pytest

from si_generator.agent_tools import check_support, inspect_structures
from si_generator.domain.bookmarks import bookmark_name_for_block_id


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


@pytest.fixture
def saved_run(tmp_path):
    directory = tmp_path / "run" / "docx"
    directory.mkdir(parents=True)
    docx = directory / "Reference_output.docx"
    shutil.copyfile(EXAMPLES / "example_1" / docx.name, docx)
    manifest = docx.with_suffix(".manifest.json")
    manifest.write_text(json.dumps({
        "run_id": "test-run",
        "artifacts": {"support_docx": str(tmp_path.parent / "old-run" / docx.name)},
        "relative_paths": {"support_docx": f"docx/{docx.name}"},
        "order": ["cmp_001", "cmp_002", "cmp_003", "cmp_004"],
        "compounds": {
            f"cmp_{index:03d}": {
                "number": number, "docx_block_id": f"compound:cmp_{index:03d}",
                "docx_bookmark": bookmark_name_for_block_id(f"compound:cmp_{index:03d}"),
                **({"domain_snapshot": {
                    "formula": "C11H11BrO2",
                    "nmr": {"spectra": {"1H": {"formatted_text": "3.8 (s, 3H)"}}},
                    "elemental_analysis": {"skip": True},
                }} if index == 1 else {}),
            }
            for index, number in enumerate(("2a", "2b", "2c", "2d"), start=1)
        },
    }), encoding="utf-8")
    return manifest


def test_check_support_reports_evidence_and_coverage_without_writing(tmp_path, saved_run):
    before = set(saved_run.parent.iterdir())
    report = check_support(tmp_path, "run")
    assert report["status"] == "passed_with_warnings"
    assert report["coverage"]["analytical_source"] == "manifest_snapshot"
    assert report["coverage"]["docx_analytical_text"] is False
    assert report["compounds"][0]["checks"] == {
        "1H": "mismatch", "13C": "insufficient_data", "HRMS": "insufficient_data", "elemental_analysis": "skipped",
    }
    assert all(value == "insufficient_data" for value in report["compounds"][1]["checks"].values())
    issue = next(item for item in report["issues"] if item["code"] == "NMR_H_COUNT_MISMATCH")
    assert (issue["compound_number"], issue["expected"], issue["found"], issue["unit"]) == ("2a", 11, 3, "H")
    assert report["support_docx"] == str(saved_run.with_name("Reference_output.docx"))
    assert set(saved_run.parent.iterdir()) == before


def test_standalone_docx_reports_partial_coverage_and_run_split_alias(tmp_path):
    docx = tmp_path / "standalone.docx"
    document = Document()
    document.add_paragraph("13C{1H} NMR")
    document.save(docx)
    report = check_support(tmp_path, docx.name)
    assert report["status"] == "incomplete"
    assert report["coverage"]["analytical_source"] is None

    paragraph = document.add_paragraph()
    paragraph.add_run("{Product.")
    paragraph.add_run("name}")
    document.save(docx)
    report = check_support(tmp_path, docx.name)
    assert report["status"] == "failed"
    assert report["issues"][0]["code"] == "DOCX_UNRESOLVED_PLACEHOLDER"


def test_ambiguous_run_folder_requires_specific_manifest(tmp_path, saved_run):
    shutil.copyfile(saved_run, saved_run.with_name("second.manifest.json"))
    report = check_support(tmp_path, "run")
    assert report["status"] == "failed"
    assert "More than one manifest" in report["issues"][0]["message"]


def test_docx_override_replaces_stale_support_path(tmp_path, saved_run):
    moved = tmp_path / "moved.docx"
    saved_run.with_name("Reference_output.docx").rename(moved)
    report = check_support(tmp_path, "run", support_docx=moved.name)
    assert report["support_docx"] == str(moved)
    assert report["docx_override"] is True
    assert report["status"] == "passed_with_warnings"


def test_workspace_scope_includes_manifest_references(tmp_path, saved_run):
    data = json.loads(saved_run.read_text(encoding="utf-8"))
    data["artifacts"]["outside"] = "../../outside.txt"
    saved_run.write_text(json.dumps(data), encoding="utf-8")
    report = check_support(tmp_path, "run")
    assert any(issue["code"] == "MANIFEST_ARTIFACT_OUTSIDE_WORKSPACE" for issue in report["issues"])
    report = inspect_structures(tmp_path, "../external.docx")
    assert report["status"] == "failed"
    assert "outside the configured workspace" in report["issues"][0]["message"]


def test_real_all_in_one_and_support_ole(tmp_path, saved_run):
    out = inspect_structures(ROOT, "examples/example_1/All_in_one_input.docx", compound_numbers=["2a"])
    assert out["status"] == "passed"
    assert [row["role"] for row in out["structures"]] == ["Product", "Reagent_1", "Product"]
    assert out["structures"][0]["location"] == {"table": 1, "row": 2, "cell": 2}
    assert out["structures"][0]["formula"] == "C11H11BrO2"
    assert out["structures"][0]["molecular_weight_g_mol"] > 0

    out = inspect_structures(tmp_path, str(saved_run.with_name("Reference_output.docx")), compound_numbers=["2a"])
    assert out["status"] == "passed"
    assert len(out["structures"]) == 1
    assert out["structures"][0]["compound_number"] == "2a"
    assert out["structures"][0]["smiles"]
    assert out["structures"][0]["location"]["bookmark"] == bookmark_name_for_block_id("compound:cmp_001")


def test_real_cell_with_multiple_molecules_is_not_guessed():
    out = inspect_structures(ROOT, "examples/example_4/Compound_table.docx", compound_numbers=["3v"])
    assert out["status"] == "incomplete"
    assert out["structures"][0]["status"] == "ambiguous"
    assert "smiles" not in out["structures"][0]


def test_cli_and_mcp_return_same_check_json(tmp_path, saved_run):
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    cli = subprocess.run(
        [sys.executable, "-m", "si_generator.agent_cli", "--root", str(tmp_path), "check-support", "run"],
        capture_output=True, check=True, timeout=30,
    )
    expected = json.loads(cli.stdout)

    async def verify():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "si_generator.agent_mcp", "--root", str(tmp_path)],
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                initialized = await session.initialize()
                assert "Auto Support Generator Agent Rules" in initialized.instructions
                tools = (await session.list_tools()).tools
                assert {tool.name for tool in tools} == {
                    "check_support", "inspect_structures", "prepare_templates", "preview_loadings", "generate_support",
                }
                assert all(tool.outputSchema and tool.annotations for tool in tools)
                assert {tool.name for tool in tools if tool.annotations.readOnlyHint} == {
                    "check_support", "inspect_structures", "preview_loadings",
                }
                response = await session.call_tool("check_support", {"path": "run"})
                assert not response.isError
                assert response.structuredContent == expected
                response = await session.call_tool("inspect_structures", {
                    "path": "run/docx/Reference_output.docx", "compound_numbers": ["2a"],
                })
                assert not response.isError
                assert response.structuredContent["structures"][0]["formula"] == "C11H11BrO2"
                resource = await session.read_resource("si://agent-rules")
                assert "compound number" in resource.contents[0].text

    asyncio.run(asyncio.wait_for(verify(), timeout=30))


def test_prepare_method_and_report_missing_loadings(tmp_path):
    from si_generator.agent_preparation import prepare_templates, preview_loadings

    document = Document()
    document.add_paragraph(
        "Cyclobutane 3d was obtained from cyclopropane 2d (200 mg, 0.8 mmol), "
        "4a (203 mg, 1.1 mmol) in DCE (1.5 mL). Rf=0.36 (petroleum ether / ethyl acetate, 4:1)."
    )
    document.save(tmp_path / "Method.docx")
    response = prepare_templates(tmp_path, "Method.docx", variable_names=["2d"], product_numbers=["3d"])
    assert response["status"] == "incomplete"
    assert response["requires_user_confirmation"]
    assert response["reference_amount_mmol"] == 0.8
    files = {key: Path(path) for key, path in response["artifacts"].items()}
    assert all(path.is_file() for path in files.values())
    parsed = json.loads(files["report"].read_text(encoding="utf-8"))
    solvent = next(entry for entry in parsed["chemicals"] if entry["role"] == "solvent")
    assert solvent["name"] == "DCE"
    assert solvent["concentration_m"] == pytest.approx(0.8 / 1.5)

    preview = preview_loadings(tmp_path, str(files["all_in_one"]))
    assert preview["status"] == "incomplete"
    assert preview["compounds"][0]["missing"] == ["reaction_scale"]
    assert preview["issues"][0]["code"] == "LOADINGS_LIMITING_MISSING"


def test_preview_loadings_matches_separate_tables():
    from si_generator.agent_preparation import preview_loadings

    preview = preview_loadings(ROOT, "examples/example_1/All_in_one_input.docx")
    separate = preview_loadings(ROOT, "examples/example_1/Compound_table.docx", input_format="separate")
    assert preview["status"] == separate["status"] == "passed"
    assert preview["compounds"] == separate["compounds"]
    row = preview["compounds"][0]
    assert row["compound_number"] == "2a"
    assert row["target_mmol"] == pytest.approx(3.4049)
    assert row["product"]["yield_percent"] == pytest.approx(64.46893)
    assert next(item["volume_mL"] for item in row["reagents"] if item["role"] == "solvent") == pytest.approx(45.399086)


def test_new_mcp_operations_from_method_to_checked_si(tmp_path):
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    document = Document()
    document.add_paragraph("Starting material A (100 mg, 1 mmol) was stirred in THF (5 mL).")
    document.save(tmp_path / "method.docx")
    shutil.copyfile(EXAMPLES / "example_1" / "All_in_one_input.docx", tmp_path / "input.docx")
    cli = subprocess.run(
        [sys.executable, "-m", "si_generator.agent_cli", "--root", str(tmp_path), "preview-loadings", "input.docx"],
        capture_output=True, check=True, timeout=30,
    )
    expected_preview = json.loads(cli.stdout)

    async def verify():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "si_generator.agent_mcp", "--root", str(tmp_path)],
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                response = await session.call_tool("prepare_templates", {"path": "method.docx", "product_numbers": ["2a"]})
                assert not response.isError
                assert Path(response.structuredContent["artifacts"]["all_in_one"]).is_file()
                response = await session.call_tool("preview_loadings", {"path": "input.docx"})
                assert response.structuredContent == expected_preview
                response = await session.call_tool("generate_support", {
                    "path": "input.docx", "options": {
                        "extract_nmr": False, "insert_spectra_as": "none", "generate_structure_names": False,
                    },
                })
                assert not response.isError
                generated = response.structuredContent
                assert generated["status"] in {"passed", "passed_with_warnings"}
                assert generated["check"]["coverage"]["document"]
                assert len(generated["check"]["compounds"]) == 4
                assert all(row["checks"]["1H"] == "insufficient_data" for row in generated["check"]["compounds"])
                assert Path(generated["artifacts"]["support_docx"]).is_file()
                assert json.loads(Path(generated["artifacts"]["agent_report"]).read_text()) == generated
                manifest = json.loads(Path(generated["artifacts"]["manifest"]).read_text(encoding="utf-8"))
                for row in expected_preview["compounds"]:
                    entry = next(item for item in manifest["compounds"].values() if item["number"] == row["compound_number"])
                    assert entry["domain_snapshot"]["reaction"]["product"] == row["product"]

    asyncio.run(asyncio.wait_for(verify(), timeout=150))


def test_generation_rejects_embedded_path_outside_workspace(tmp_path):
    from si_generator.agent_generation import GenerationOptions, generate_support

    document = Document()
    table = document.add_table(rows=2, cols=3)
    for cell, label in zip(table.rows[0].cells, ("number", "name", "CIF files")):
        cell.text = label
    for cell, value in zip(table.rows[1].cells, ("2a", "Example", "../outside.cif")):
        cell.text = value
    document.save(tmp_path / "input.docx")
    response = generate_support(tmp_path, "input.docx", options=GenerationOptions(
        input_format="separate", extract_nmr=False, insert_spectra_as="none", generate_structure_names=False,
    ))
    assert response["status"] == "failed"
    assert "outside the configured workspace" in response["issues"][0]["message"]
    assert "check" not in response


def test_generation_keeps_existing_files_and_fails_before_check_on_number_mismatch(tmp_path):
    from si_generator.agent_generation import GenerationOptions, generate_support

    shutil.copyfile(EXAMPLES / "example_1" / "All_in_one_input.docx", tmp_path / "input.docx")
    (tmp_path / "spectra" / "99a").mkdir(parents=True)
    (tmp_path / "spectra" / "99a" / "fid").write_bytes(b"test")
    output = tmp_path / "results"
    output.mkdir()
    existing = output / "support_information.docx"
    existing.write_bytes(b"existing file")
    response = generate_support(tmp_path, "input.docx", output_folder="results", options=GenerationOptions(
        spectra_source="spectra", extract_nmr=False, insert_spectra_as="none", generate_structure_names=False,
    ))
    assert response["status"] == "failed"
    assert any(issue["code"] == "SPECTRA_SOURCE_INPUT_MISMATCH" for issue in response["issues"])
    assert "check" not in response
    assert existing.read_bytes() == b"existing file"
