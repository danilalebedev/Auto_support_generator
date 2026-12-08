from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .types import BaselineMode, SpectrumEmbedMode
from ..output_layout import output_root_for


InputKind = Literal["csv", "word"]
AddMethodMode = Literal["same_series", "new_method"]


@dataclass(slots=True)
class GenerateSIRequest:
    input_path: Path
    input_kind: InputKind
    output_path: Path
    unified_input_docx: Path | None = None
    resolved_compound_table_docx: Path | None = None
    series_folder: Path | None = None
    template_docx: Path | None = None
    references_path: Path | None = None
    spectra_source: Path | None = None
    spectra_zip: Path | None = None
    crystallography_template_docx: Path | None = None
    cif_source: Path | None = None
    cif_reporter_root: Path | None = None
    loadings_schema_docx: Path | None = None
    loadings_scope_docx: Path | None = None
    mnova_exe: Path | None = None
    mnova_graphics_profile: Path | None = None
    mnova_graphics_profile_1h: Path | None = None
    mnova_graphics_profile_13c: Path | None = None
    no_extract_nmr: bool = False
    insert_spectra_as: SpectrumEmbedMode = "png"
    target_signal_height_fraction: float = 0.80
    peak_threshold_fraction: float | None = None
    peak_threshold_fraction_1h: float | None = None
    peak_threshold_fraction_13c: float | None = None
    x_range_ppm_1h: tuple[float, float] = (-1.0, 12.0)
    x_range_ppm_13c: tuple[float, float] = (-10.0, 210.0)
    baseline_mode: BaselineMode = "auto"
    baseline_apply_1h: bool = False
    baseline_apply_13c: bool = True
    baseline_poly_order: int = 3
    whittaker_lambda: float = 100000.0
    whittaker_asymmetry: float = 0.001
    highlight_solvent_peaks: bool = False
    generate_loadings: bool = False
    calculate_elemental_analysis: bool = False
    extract_structure_metadata: bool = False
    only: tuple[str, ...] = ()
    insert_chemdraw: bool = False
    no_check_support: bool = False
    journal_profile_id: str = "organic.default"
    show_scope: bool = False
    scope_conditions: str = ""
    scope_title: str = "Reaction and compound scope"
    workspace_root: Path | None = None
    generate_structure_names: bool = True

    @property
    def input_base_dir(self) -> Path:
        return self.compound_table_path.parent

    @property
    def compound_table_path(self) -> Path:
        return self.resolved_compound_table_docx or self.input_path

    @property
    def output_dir(self) -> Path:
        return output_root_for(self.output_path)

    @property
    def resolved_spectra_source(self) -> Path | None:
        return self.spectra_source or self.spectra_zip


@dataclass(slots=True)
class CheckSIRequest:
    manifest_path: Path
    support_docx: Path | None = None
    strict_artifacts: bool = True


@dataclass(slots=True)
class PatchSIRequest:
    manifest_path: Path
    renumber: dict[str, str] = field(default_factory=dict)
    remove: tuple[str, ...] = ()
    reorder: tuple[str, ...] = ()
    swap: tuple[tuple[str, str], ...] = ()
    support_docx: Path | None = None
    output_folder: Path | None = None
    strict_artifacts: bool = True
    journal_profile_id: str | None = None


@dataclass(slots=True)
class AddCompoundsRequest:
    manifest_path: Path
    input_path: Path
    input_kind: InputKind
    output_docx: Path | None = None
    output_folder: Path | None = None
    method_mode: AddMethodMode = "same_series"
    previous_output_dir: Path | None = None
    support_docx: Path | None = None
    template_docx: Path | None = None
    references_path: Path | None = None
    loadings_schema_docx: Path | None = None
    loadings_scope_docx: Path | None = None
    spectra_source: Path | None = None
    spectra_zip: Path | None = None
    cif_source: Path | None = None
    crystallography_template_docx: Path | None = None
    mnova_exe: Path | None = None
    mnova_graphics_profile: Path | None = None
    mnova_graphics_profile_1h: Path | None = None
    mnova_graphics_profile_13c: Path | None = None
    no_extract_nmr: bool = False
    insert_spectra_as: SpectrumEmbedMode = "png"
    target_signal_height_fraction: float = 0.80
    peak_threshold_fraction: float | None = None
    peak_threshold_fraction_1h: float | None = None
    peak_threshold_fraction_13c: float | None = None
    x_range_ppm_1h: tuple[float, float] = (-1.0, 12.0)
    x_range_ppm_13c: tuple[float, float] = (-10.0, 210.0)
    baseline_mode: BaselineMode = "auto"
    baseline_apply_1h: bool = False
    baseline_apply_13c: bool = True
    baseline_poly_order: int = 3
    whittaker_lambda: float = 100000.0
    whittaker_asymmetry: float = 0.001
    highlight_solvent_peaks: bool = False
    generate_loadings: bool = False
    calculate_elemental_analysis: bool = False
    no_check_support: bool = False
    strict_artifacts: bool = True
    journal_profile_id: str | None = None

    @property
    def resolved_spectra_source(self) -> Path | None:
        return self.spectra_source or self.spectra_zip
