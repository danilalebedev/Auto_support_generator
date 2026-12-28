from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from si_generator.gui import (
    _build_add_compounds_request,
    _build_add_compounds_summary,
    _build_check_summary,
    _build_check_request,
    _build_generate_request,
    _build_patch_request,
    _build_patch_summary,
    _build_result_summary,
    _previous_output_defaults,
    _dialog_initialdir,
    _example_field_updates,
    _existing_result_path,
    _mousewheel_units,
    _next_available_docx_path,
    _output_docx_from_folder,
    _format_peak_threshold_percent,
    _failure_dialog_message,
    _validated_ppm_range,
    _report_overview,
    copy_starter_files_to,
    _validated_peak_threshold_fraction,
    _validated_target_signal_height_fraction,
)
from si_generator.graph.state import CheckSIRequest


class GuiWorkflowTests(unittest.TestCase):
    def test_cif_input_is_optional_and_independent_of_spectra(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "Compound_table.docx"
            table.touch()
            cif = root / "CIF_source"
            cif.mkdir()
            arguments = dict(input_kind="word", input_path_text=str(table), output_docx_text=str(root / "si.docx"))
            empty = _build_generate_request(**arguments)
            filled = _build_generate_request(**arguments, cif_source_text=str(cif))
            self.assertIsNone(empty.cif_source)
            self.assertEqual(filled.cif_source, cif)
            self.assertIsNone(filled.resolved_spectra_source)

    def test_series_mode_ignores_hidden_separate_input_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = _build_generate_request(
                input_kind="word", input_mode="series", series_folder_text=str(root),
                input_path_text="missing.docx", template_docx_text="missing_template.docx",
                spectra_source_text="missing_spectra", cif_source_text="missing_cifs",
                output_docx_text=str(root / "si.docx"), generate_loadings=True,
            )
            self.assertEqual(request.series_folder, root)
            self.assertIsNone(request.cif_source)
            self.assertIsNone(request.resolved_spectra_source)
            self.assertIsNone(request.template_docx)

    def test_build_generate_request_accepts_single_all_in_one_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            unified = root / "All_in_one_input.docx"
            unified.write_bytes(b"placeholder")

            request = _build_generate_request(
                input_kind="word",
                input_mode="all_in_one",
                input_path_text="",
                unified_input_text=str(unified),
                output_docx_text=str(root / "support.docx"),
                generate_loadings=True,
                loadings_schema_text="",
                loadings_scope_text="",
                insert_spectra_as="none",
            )

        self.assertEqual(request.input_path, unified)
        self.assertEqual(request.unified_input_docx, unified)
        self.assertIsNone(request.loadings_schema_docx)
        self.assertIsNone(request.loadings_scope_docx)

    def test_builds_graph_request_from_gui_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            spectra = root / "spectra.zip"
            schema = root / "Reaction_schema.docx"
            scope = root / "Scope.docx"
            graphics_profile = root / "default.mngp"
            h1_profile = root / "h1.mngp"
            c13_profile = root / "c13.mngp"
            output = root / "support_information.docx"
            table.write_text("placeholder", encoding="utf-8")
            spectra.write_text("placeholder", encoding="utf-8")
            schema.write_text("placeholder", encoding="utf-8")
            scope.write_text("placeholder", encoding="utf-8")
            graphics_profile.write_text("placeholder", encoding="utf-8")
            h1_profile.write_text("placeholder", encoding="utf-8")
            c13_profile.write_text("placeholder", encoding="utf-8")

            request = _build_generate_request(
                input_kind="word",
                input_path_text=str(table),
                output_docx_text=str(output),
                spectra_source_text=str(spectra),
                references_text="",
                loadings_schema_text=str(schema),
                loadings_scope_text=str(scope),
                mnova_graphics_profile_text=str(graphics_profile),
                mnova_graphics_profile_1h_text=str(h1_profile),
                mnova_graphics_profile_13c_text=str(c13_profile),
                peak_threshold_1h_percent_text="8",
                peak_threshold_13c_percent_text="3,5",
                target_signal_height_percent_text="72",
                h1_ppm_min_text="-0,5",
                h1_ppm_max_text="11.5",
                c13_ppm_min_text="205",
                c13_ppm_max_text="-5",
                baseline_mode_text="whittaker",
                baseline_apply_1h=True,
                baseline_apply_13c=False,
                baseline_poly_order_text="5",
                whittaker_lambda_text="250000",
                whittaker_asymmetry_text="0,002",
                generate_loadings=True,
                calculate_elemental_analysis=True,
                check_support=False,
            )

        self.assertEqual(request.input_path, table)
        self.assertEqual(request.input_kind, "word")
        self.assertEqual(request.output_path, output)
        self.assertEqual(request.spectra_source, spectra)
        self.assertEqual(request.resolved_spectra_source, spectra)
        self.assertEqual(request.loadings_schema_docx, schema)
        self.assertEqual(request.loadings_scope_docx, scope)
        self.assertEqual(request.mnova_graphics_profile, graphics_profile)
        self.assertEqual(request.mnova_graphics_profile_1h, h1_profile)
        self.assertEqual(request.mnova_graphics_profile_13c, c13_profile)
        self.assertEqual(request.peak_threshold_fraction_1h, 0.08)
        self.assertEqual(request.peak_threshold_fraction_13c, 0.035)
        self.assertEqual(request.target_signal_height_fraction, 0.72)
        self.assertEqual(request.x_range_ppm_1h, (-0.5, 11.5))
        self.assertEqual(request.x_range_ppm_13c, (-5.0, 205.0))
        self.assertEqual(request.baseline_mode, "whittaker")
        self.assertTrue(request.baseline_apply_1h)
        self.assertFalse(request.baseline_apply_13c)
        self.assertEqual(request.baseline_poly_order, 5)
        self.assertEqual(request.whittaker_lambda, 250000.0)
        self.assertEqual(request.whittaker_asymmetry, 0.002)
        self.assertTrue(request.generate_loadings)
        self.assertTrue(request.calculate_elemental_analysis)
        self.assertTrue(request.no_check_support)

    def test_builds_graph_request_from_folder_spectra_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            spectra_folder = root / "spectra"
            output = root / "support_information.docx"
            table.write_text("placeholder", encoding="utf-8")
            spectra_folder.mkdir()

            request = _build_generate_request(
                input_kind="word",
                input_path_text=str(table),
                output_docx_text=str(output),
                spectra_source_text=str(spectra_folder),
            )

        self.assertEqual(request.spectra_source, spectra_folder)
        self.assertEqual(request.resolved_spectra_source, spectra_folder)

    def test_generate_request_accepts_journal_label(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            table.write_text("placeholder", encoding="utf-8")

            request = _build_generate_request(
                input_kind="word",
                input_path_text=str(table),
                output_docx_text=str(root / "support.docx"),
                journal_profile_text="Nature - Communications Chemistry",
            )

        self.assertEqual(request.journal_profile_id, "nature.commschem")

    def test_shared_peak_threshold_populates_both_nuclei(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            output = root / "support_information.docx"
            table.write_text("placeholder", encoding="utf-8")

            request = _build_generate_request(
                input_kind="word",
                input_path_text=str(table),
                output_docx_text=str(output),
                peak_threshold_percent_text="9",
            )

        self.assertEqual(request.peak_threshold_fraction, 0.09)
        self.assertEqual(request.peak_threshold_fraction_1h, 0.09)
        self.assertEqual(request.peak_threshold_fraction_13c, 0.09)

    def test_peak_threshold_validation_accepts_percent_fraction_and_comma(self) -> None:
        self.assertEqual(_validated_peak_threshold_fraction("6"), 0.06)
        self.assertEqual(_validated_peak_threshold_fraction("0.06"), 0.06)
        self.assertEqual(_validated_peak_threshold_fraction("3,5"), 0.035)
        self.assertEqual(_validated_peak_threshold_fraction("", 0.04), 0.04)
        self.assertEqual(_format_peak_threshold_percent(0.04), "4")

    def test_peak_threshold_validation_rejects_invalid_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "Peak threshold must be a number"):
            _validated_peak_threshold_fraction("abc")
        with self.assertRaisesRegex(ValueError, "between 0 and 100"):
            _validated_peak_threshold_fraction("120")

    def test_target_signal_height_validation_accepts_percent_fraction_and_comma(self) -> None:
        self.assertEqual(_validated_target_signal_height_fraction("80"), 0.8)
        self.assertEqual(_validated_target_signal_height_fraction("0.8"), 0.8)
        self.assertEqual(_validated_target_signal_height_fraction("72,5"), 0.725)
        self.assertEqual(_validated_target_signal_height_fraction(""), 0.8)

    def test_target_signal_height_validation_rejects_invalid_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "Signal height must be a number"):
            _validated_target_signal_height_fraction("abc")
        with self.assertRaisesRegex(ValueError, "between 20 and 95"):
            _validated_target_signal_height_fraction("10")

    def test_ppm_range_validation_accepts_comma_and_reversed_order(self) -> None:
        self.assertEqual(_validated_ppm_range("-1", "12", "1H ppm range"), (-1.0, 12.0))
        self.assertEqual(_validated_ppm_range("210", "-10,5", "13C ppm range"), (-10.5, 210.0))

    def test_ppm_range_validation_rejects_invalid_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "must contain two numeric"):
            _validated_ppm_range("abc", "12", "1H ppm range")
        with self.assertRaisesRegex(ValueError, "must be different"):
            _validated_ppm_range("12", "12", "1H ppm range")

    def test_rejects_missing_input_file(self) -> None:
        with self.assertRaisesRegex(ValueError, "compound table"):
            _build_generate_request(
                input_kind="word",
                input_path_text="missing.docx",
                output_docx_text="support_information.docx",
            )

    def test_rejects_directory_input_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            with self.assertRaisesRegex(ValueError, "must be a file"):
                _build_generate_request(
                    input_kind="word",
                    input_path_text=str(root),
                    output_docx_text=str(root / "support_information.docx"),
                )

    def test_rejects_wrong_optional_file_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            spectra = root / "spectra.txt"
            table.write_text("placeholder", encoding="utf-8")
            spectra.write_text("placeholder", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Spectra source must have one of these extensions"):
                _build_generate_request(
                    input_kind="word",
                    input_path_text=str(table),
                    output_docx_text=str(root / "support_information.docx"),
                    spectra_zip_text=str(spectra),
                )

    def test_rejects_incomplete_loadings_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            schema = root / "Reaction_schema.docx"
            table.write_text("placeholder", encoding="utf-8")
            schema.write_text("placeholder", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "both reagent loadings files"):
                _build_generate_request(
                    input_kind="word",
                    input_path_text=str(table),
                    output_docx_text=str(root / "support_information.docx"),
                    loadings_schema_text=str(schema),
                    generate_loadings=True,
                )

    def test_rejects_directory_mnova_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            table.write_text("placeholder", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "MestReNova .exe must be a file"):
                _build_generate_request(
                    input_kind="word",
                    input_path_text=str(table),
                    output_docx_text=str(root / "support_information.docx"),
                    mnova_exe_text=str(root),
                )

    def test_rejects_wrong_mnova_graphics_profile_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "input.docx"
            profile = root / "default.txt"
            table.write_text("placeholder", encoding="utf-8")
            profile.write_text("placeholder", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Mnova graphics .mngp must have"):
                _build_generate_request(
                    input_kind="word",
                    input_path_text=str(table),
                    output_docx_text=str(root / "support_information.docx"),
                    mnova_graphics_profile_text=str(profile),
                )

    def test_builds_result_summary_from_graph_state_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "support_information.docx"
            input_docx = root / "input.docx"
            package = root / "processed_spectra.zip"
            processed_mnova = root / "processed_mnova"
            mnova_reports = root / "mnova_reports"
            logs = root / "logs"
            manifest = root / "support_information.manifest.json"
            run_summary = root / "support_information.run_summary.json"
            warnings = logs / "input_warnings.txt"
            support_warnings = logs / "support_warnings.txt"
            processed_mnova.mkdir()
            mnova_reports.mkdir()
            logs.mkdir()
            input_docx.write_text("placeholder", encoding="utf-8")
            run_summary.write_text(
                '{"status":"completed_with_warnings","compound_count":2,'
                '"issue_counts":{"warning":3},'
                '"issue_code_counts":{"HRMS_MISMATCH":2,"NMR_H_COUNT_MISMATCH":1}}',
                encoding="utf-8",
            )
            state = {
                "request": _build_generate_request(
                    input_kind="word",
                    input_path_text=str(input_docx),
                    output_docx_text=str(output),
                ),
                "output_path": output,
                "artifacts": {
                    "support_docx": str(output),
                    "processed_spectra_zip": str(package),
                    "processed_mnova_dir": str(processed_mnova),
                    "mnova_reports_dir": str(mnova_reports),
                    "logs_dir": str(logs),
                    "manifest": str(manifest),
                    "run_summary": str(run_summary),
                    "input_warnings": str(warnings),
                    "support_warnings": str(support_warnings),
                },
            }

            summary = _build_result_summary(state)

        self.assertEqual(summary["support_docx"], str(output.resolve()))
        self.assertEqual(summary["processed_spectra_zip"], str(package.resolve()))
        self.assertEqual(summary["processed_mnova_dir"], str(processed_mnova.resolve()))
        self.assertEqual(summary["mnova_reports_dir"], str(mnova_reports.resolve()))
        self.assertEqual(summary["logs_dir"], str(logs.resolve()))
        self.assertEqual(summary["manifest"], str(manifest.resolve()))
        self.assertEqual(summary["run_summary"], str(run_summary.resolve()))
        self.assertEqual(summary["input_warnings"], str(warnings.resolve()))
        self.assertEqual(summary["support_warnings"], str(support_warnings.resolve()))
        self.assertEqual(
            summary["overview"],
            "Status: completed with warnings | Compounds: 2 | Warnings: 3 | Top issues: HRMS_MISMATCH x2, NMR_H_COUNT_MISMATCH x1",
        )

    def test_builds_check_request_from_manifest_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "support_information.manifest.json"
            manifest.write_text("{}", encoding="utf-8")

            request = _build_check_request(str(manifest))

        self.assertEqual(request.manifest_path, manifest)

    def test_builds_check_summary_from_report_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "support_information.manifest.json"
            report = root / "support_information.check_report.json"
            manifest.write_text("{}", encoding="utf-8")
            report.write_text('{"status":"pass","issue_counts":{}}', encoding="utf-8")

            summary = _build_check_summary(
                {"artifacts": {"manifest": str(manifest), "check_report": str(report)}},
                CheckSIRequest(manifest_path=manifest),
            )

        self.assertEqual(summary["manifest"], str(manifest.resolve()))
        self.assertEqual(summary["run_summary"], str(report.resolve()))
        self.assertEqual(summary["overview"], "Status: pass | Issues: 0")

    def test_builds_patch_request_from_gui_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "support_information.manifest.json"
            support = root / "support_information.docx"
            manifest.write_text("{}", encoding="utf-8")
            support.write_text("placeholder", encoding="utf-8")

            request = _build_patch_request(
                source_output_folder_text=str(root),
                operation_text="renumber",
                instruction_text="2a=3a,2b=3b",
                support_docx_text=str(support),
            )

        self.assertEqual(request.manifest_path, manifest)
        self.assertEqual(request.support_docx, support)
        self.assertEqual(request.renumber, {"2a": "3a", "2b": "3b"})
        self.assertEqual(request.remove, ())
        self.assertEqual(request.reorder, ())
        self.assertEqual(request.swap, ())
        self.assertIsNone(request.output_folder)

    def test_builds_multi_pair_swap_request_from_gui_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "support_information.manifest.json"
            support = Path(tmp) / "support_information.docx"
            manifest.write_text("{}", encoding="utf-8")
            support.write_text("placeholder", encoding="utf-8")

            request = _build_patch_request(
                source_output_folder_text=str(Path(tmp)),
                operation_text="swap",
                instruction_text="2a=3a,2b=3b",
            )

        self.assertEqual(request.swap, (("2a", "3a"), ("2b", "3b")))
        self.assertEqual(request.renumber, {})

    def test_patch_request_resolves_manifest_and_support_from_run_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_root = Path(tmp) / "output" / "runs" / "demo"
            docx_dir = run_root / "docx"
            docx_dir.mkdir(parents=True)
            manifest = docx_dir / "support_information.manifest.json"
            support = docx_dir / "support_information.docx"
            manifest.write_text("{}", encoding="utf-8")
            support.write_text("placeholder", encoding="utf-8")

            request = _build_patch_request(
                source_output_folder_text=str(run_root),
                operation_text="remove",
                instruction_text="2a,2c",
            )

        self.assertEqual(request.manifest_path, manifest)
        self.assertEqual(request.support_docx, support)
        self.assertEqual(request.remove, ("2a", "2c"))

    def test_patch_request_rejects_folder_without_generated_output_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "not a generated Auto Support output"):
                _build_patch_request(
                    source_output_folder_text=tmp,
                    operation_text="renumber",
                    instruction_text="2a=3a",
                )

    def test_patch_request_builds_journal_reformat_without_mapping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "support_information.manifest.json").write_text("{}", encoding="utf-8")
            (root / "support_information.docx").write_text("placeholder", encoding="utf-8")

            request = _build_patch_request(
                source_output_folder_text=str(root),
                operation_text="reformat",
                instruction_text="",
                journal_profile_text="ACS - Journal of Organic Chemistry",
            )

        self.assertEqual(request.journal_profile_id, "acs.joc")
        self.assertFalse(request.renumber)
        self.assertFalse(request.remove)

    def test_patch_request_allows_support_override_when_original_docx_was_moved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_root = root / "output" / "runs" / "demo"
            docx_dir = run_root / "docx"
            docx_dir.mkdir(parents=True)
            manifest = docx_dir / "support_information.manifest.json"
            override = root / "moved_support.docx"
            manifest.write_text("{}", encoding="utf-8")
            override.write_text("placeholder", encoding="utf-8")

            request = _build_patch_request(
                source_output_folder_text=str(run_root),
                support_docx_text=str(override),
                operation_text="renumber",
                instruction_text="2a=3a",
            )

        self.assertEqual(request.manifest_path, manifest)
        self.assertEqual(request.support_docx, override)

    def test_patch_request_requires_operation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "support_information.manifest.json"
            support = Path(tmp) / "support_information.docx"
            manifest.write_text("{}", encoding="utf-8")
            support.write_text("placeholder", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "instructions for the renumber"):
                _build_patch_request(
                    source_output_folder_text=str(Path(tmp)),
                    operation_text="renumber",
                    instruction_text="",
                )

    def test_builds_patch_summary_from_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            support = root / "patched.docx"
            manifest = root / "patched.manifest.json"
            report = root / "patched.patch_report.json"
            report.write_text('{"status":"fail","issue_counts":{"error":1,"warning":2}}', encoding="utf-8")

            summary = _build_patch_summary(
                {
                    "artifacts": {
                        "support_docx": str(support),
                        "manifest": str(manifest),
                        "patch_report": str(report),
                    }
                }
            )

        self.assertEqual(summary["support_docx"], str(support.resolve()))
        self.assertEqual(summary["manifest"], str(manifest.resolve()))
        self.assertEqual(summary["run_summary"], str(report.resolve()))
        self.assertEqual(summary["overview"], "Status: fail | Errors: 1 | Warnings: 2")

    def test_builds_add_compounds_summary_from_add_report_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            support = root / "combined.docx"
            manifest = root / "combined.manifest.json"
            report = root / "combined.add_report.json"
            report.write_text('{"status":"pass","issue_counts":{}}', encoding="utf-8")

            summary = _build_add_compounds_summary(
                {
                    "artifacts": {
                        "support_docx": str(support),
                        "manifest": str(manifest),
                        "add_report": str(report),
                    }
                }
            )

        self.assertEqual(summary["support_docx"], str(support.resolve()))
        self.assertEqual(summary["manifest"], str(manifest.resolve()))
        self.assertEqual(summary["run_summary"], str(report.resolve()))
        self.assertEqual(summary["overview"], "Status: pass | Issues: 0")

    def test_builds_add_compounds_request_from_word_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "support_information.manifest.json"
            new_table = root / "new_compounds.docx"
            schema = root / "Reaction_schema.docx"
            scope = root / "Scope.docx"
            output_folder = root / "output"
            manifest.write_text("{}", encoding="utf-8")
            new_table.write_text("placeholder", encoding="utf-8")
            schema.write_text("schema", encoding="utf-8")
            scope.write_text("scope", encoding="utf-8")

            request = _build_add_compounds_request(
                manifest_text=str(manifest),
                support_docx_text="",
                input_kind="word",
                method_mode_text="new_method",
                input_path_text=str(new_table),
                output_folder_text=str(output_folder),
                loadings_schema_docx_text=str(schema),
                loadings_scope_docx_text=str(scope),
                target_signal_height_percent_text="85",
                generate_loadings=True,
                calculate_elemental_analysis=True,
            )

        self.assertEqual(request.manifest_path, manifest)
        self.assertEqual(request.input_path, new_table)
        self.assertEqual(request.input_kind, "word")
        self.assertIsNone(request.output_docx)
        self.assertEqual(request.output_folder, output_folder)
        self.assertEqual(request.method_mode, "new_method")
        self.assertEqual(request.loadings_schema_docx, schema)
        self.assertEqual(request.loadings_scope_docx, scope)
        self.assertTrue(request.generate_loadings)
        self.assertEqual(request.target_signal_height_fraction, 0.85)
        self.assertTrue(request.calculate_elemental_analysis)

    def test_builds_add_request_from_previous_output_folder_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            previous = root / "old_run"
            docx_dir = previous / "docx"
            docx_dir.mkdir(parents=True)
            manifest = docx_dir / "support_information.manifest.json"
            support = docx_dir / "support_information.docx"
            new_table = root / "new_compounds.docx"
            output_folder = root / "output"
            manifest.write_text("{}", encoding="utf-8")
            support.write_text("support", encoding="utf-8")
            new_table.write_text("table", encoding="utf-8")

            request = _build_add_compounds_request(
                manifest_text="",
                fallback_manifest_text=str(root / "last_patch.manifest.json"),
                support_docx_text="",
                previous_output_dir_text=str(previous),
                input_kind="word",
                method_mode_text="same_series",
                input_path_text=str(new_table),
                output_folder_text=str(output_folder),
            )

        self.assertEqual(request.previous_output_dir, previous)
        self.assertEqual(request.manifest_path, manifest)
        self.assertEqual(request.support_docx, support)

    def test_rejects_manifest_from_different_run_than_add_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            previous = root / "old_run"
            previous.mkdir()
            (previous / "support_information.manifest.json").write_text("{}", encoding="utf-8")
            other_manifest = root / "last_patch.manifest.json"
            other_manifest.write_text("{}", encoding="utf-8")
            new_table = root / "new_compounds.docx"
            new_table.touch()
            with self.assertRaisesRegex(ValueError, "does not match the previous output folder"):
                _build_add_compounds_request(manifest_text=str(other_manifest), support_docx_text="",
                                             previous_output_dir_text=str(previous), input_kind="word",
                                             input_path_text=str(new_table))

    def test_previous_output_defaults_accepts_docx_subfolder_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docx_dir = root / "docx"
            docx_dir.mkdir()
            manifest = docx_dir / "support_information.manifest.json"
            support = docx_dir / "support_information.docx"
            manifest.write_text("{}", encoding="utf-8")
            support.write_text("support", encoding="utf-8")

            resolved_manifest, resolved_support = _previous_output_defaults(root)

        self.assertEqual(resolved_manifest, manifest)
        self.assertEqual(resolved_support, support)

    def test_add_schema_or_scope_enables_loadings_for_add_request(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "support_information.manifest.json"
            new_table = root / "new_compounds.docx"
            schema = root / "Reaction_schema.docx"
            scope = root / "Scope.docx"
            output_folder = root / "output"
            manifest.write_text("{}", encoding="utf-8")
            new_table.write_text("table", encoding="utf-8")
            schema.write_text("schema", encoding="utf-8")
            scope.write_text("scope", encoding="utf-8")

            request = _build_add_compounds_request(
                manifest_text=str(manifest),
                support_docx_text="",
                input_kind="word",
                method_mode_text="new_method",
                input_path_text=str(new_table),
                output_folder_text=str(output_folder),
                loadings_schema_docx_text=str(schema),
                loadings_scope_docx_text=str(scope),
                generate_loadings=False,
            )

        self.assertTrue(request.generate_loadings)
        self.assertEqual(request.loadings_schema_docx, schema)
        self.assertEqual(request.loadings_scope_docx, scope)

    def test_report_overview_ignores_missing_or_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "broken.json"
            report.write_text("{", encoding="utf-8")

            invalid_result = _report_overview(str(report))
            missing_result = _report_overview(str(Path(tmp) / "missing.json"))

        self.assertEqual(invalid_result, "")
        self.assertEqual(missing_result, "")

    def test_failure_dialog_message_includes_issue_details_and_file_path(self) -> None:
        message = _failure_dialog_message(
            {
                "error": "Generation failed",
                "issues": [
                    {
                        "code": "LOADINGS_SCOPE_INPUT_MISMATCH",
                        "severity": "error",
                        "message": (
                            "Reaction loadings cannot be calculated because compound numbers in Scope.docx and "
                            "compound table do not match. Input compounds: 2e, 2f. Scope products: 2a, 2b."
                        ),
                        "path": "C:/data/Scope.docx",
                    }
                ],
                "summary": {"run_summary": "C:/data/support_information.run_summary.json"},
            }
        )

        self.assertIn("Generation failed", message)
        self.assertIn("LOADINGS_SCOPE_INPUT_MISMATCH", message)
        self.assertIn("Input compounds: 2e, 2f", message)
        self.assertIn("Scope products: 2a, 2b", message)
        self.assertIn("File: C:/data/Scope.docx", message)
        self.assertIn("Report: C:/data/support_information.run_summary.json", message)

    def test_existing_result_path_returns_resolved_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "support_information.docx"
            path.write_text("placeholder", encoding="utf-8")

            result = _existing_result_path(str(path), "Support .docx")

        self.assertEqual(result, path.resolve())

    def test_existing_result_path_rejects_empty_or_missing_path(self) -> None:
        with self.assertRaisesRegex(ValueError, "not been generated"):
            _existing_result_path("", "Manifest")
        with self.assertRaisesRegex(ValueError, "does not exist"):
            _existing_result_path("missing.manifest.json", "Manifest")

    def test_next_available_docx_path_skips_existing_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "support_information.docx"
            first = root / "support_information_1.docx"
            output.write_text("open in Word", encoding="utf-8")
            first.write_text("existing", encoding="utf-8")

            result = _next_available_docx_path(output)

        self.assertEqual(result, (root / "support_information_2.docx").resolve())

    def test_dialog_initialdir_uses_existing_file_parent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            file_path = Path(tmp) / "input.docx"
            file_path.write_text("placeholder", encoding="utf-8")

            result = _dialog_initialdir(str(file_path))

        self.assertEqual(result, str(file_path.parent.resolve()))

    def test_dialog_initialdir_uses_existing_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = _dialog_initialdir(Path(tmp))

        self.assertEqual(result, str(Path(tmp).resolve()))

    def test_dialog_initialdir_uses_future_file_parent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            future_path = Path(tmp) / "support_information.docx"

            result = _dialog_initialdir(str(future_path))

        self.assertEqual(result, str(Path(tmp).resolve()))

    def test_dialog_initialdir_falls_back_to_next_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fallback = Path(tmp) / "input.docx"
            fallback.write_text("placeholder", encoding="utf-8")

            result = _dialog_initialdir(Path(tmp) / "missing" / "out.docx", fallback)

        self.assertEqual(result, str(fallback.parent.resolve()))

    def test_output_docx_from_folder_uses_standard_support_name(self) -> None:
        self.assertEqual(
            _output_docx_from_folder(str(Path("output/runs/demo")), "old/custom.docx"),
            str(Path("output/runs/demo") / "support_information.docx"),
        )
        self.assertEqual(_output_docx_from_folder("", "old/custom.docx"), "old/custom.docx")

    def test_example_field_updates_clear_project_specific_paths(self) -> None:
        updates = _example_field_updates(
            Path("examples/example_1/Compound_table.docx"),
            Path("examples/example_1/Spectra_source"),
            Path("output/docx/support_information.docx"),
        )

        self.assertEqual(updates["input_kind"], "word")
        self.assertEqual(updates["input_path"], str(Path("examples/example_1/Compound_table.docx")))
        self.assertEqual(updates["spectra_zip"], str(Path("examples/example_1/Spectra_source")))
        self.assertEqual(updates["output_docx"], str(Path("output/docx/support_information.docx")))
        self.assertEqual(updates["output_folder"], str(Path("output/docx")))
        self.assertEqual(updates["template_docx"], str(Path("examples/example_1/SI_template.docx")))
        self.assertEqual(updates["loadings_schema_docx"], str(Path("examples/example_1/Reaction_schema.docx")))
        self.assertEqual(updates["loadings_scope_docx"], str(Path("examples/example_1/Scope.docx")))
        self.assertEqual(updates["mnova_graphics_profile"], "")
        self.assertTrue(Path(updates["mnova_graphics_profile_1h"]).name == "classic_1H.mngp")
        self.assertTrue(Path(updates["mnova_graphics_profile_13c"]).name == "classic_13C.mngp")
        self.assertEqual(updates["h1_ppm_min"], "-1")
        self.assertEqual(updates["h1_ppm_max"], "12")
        self.assertEqual(updates["c13_ppm_min"], "-10")
        self.assertEqual(updates["c13_ppm_max"], "210")
        self.assertEqual(updates["existing_manifest"], "")
        self.assertEqual(updates["patch_operation"], "renumber")
        self.assertEqual(updates["patch_instruction"], "")
        self.assertEqual(updates["patch_source_output_dir"], "")
        self.assertEqual(updates["add_output_folder"], str(Path("output/docx")))
        self.assertNotIn("mnova_exe", updates)

    def test_copy_starter_files_copies_expected_files_to_unique_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            examples_root = root / "examples"
            example_names = (
                "example_1",
                "example_2",
                "example_3",
                "example_4",
                "example_5",
            )
            for example_name in example_names:
                example = examples_root / example_name
                example.mkdir(parents=True)
                (example / "Compound_table.docx").write_text("placeholder", encoding="utf-8")

            first = copy_starter_files_to(root, examples_root=examples_root)
            second = copy_starter_files_to(root, examples_root=examples_root)

            for example_name in example_names:
                self.assertTrue((first / example_name / "Compound_table.docx").exists())
            self.assertEqual(second.name, "AutoSupportGenerator_examples_2")

    def test_mousewheel_units_scroll_in_platform_direction(self) -> None:
        self.assertEqual(_mousewheel_units(120), -1)
        self.assertEqual(_mousewheel_units(-120), 1)
        self.assertEqual(_mousewheel_units(0), 0)


if __name__ == "__main__":
    unittest.main()
