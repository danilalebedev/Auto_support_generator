from __future__ import annotations

from ..state import GenerateSIState
from ...domain.manifest import resolve_workspace_path
from ...input_table import read_compounds
from ...word_input import read_word_compounds


def read_input_table_node(state: GenerateSIState) -> dict:
    request = state["request"]
    if request.input_kind == "word":
        name_options = {} if request.generate_structure_names else {"generate_structure_names": False}
        compounds = read_word_compounds(
            request.compound_table_path,
            extract_structure_metadata=request.extract_structure_metadata,
            **name_options,
        )
    else:
        compounds = read_compounds(request.input_path)

    if request.workspace_root:
        base = request.input_path.parent if request.unified_input_docx else request.input_base_dir
        for compound in compounds:
            for field in ("h1_spectrum_path", "c13_spectrum_path", "cif_folder", "spectra_1d_folder", "spectra_2d_folder"):
                if path := getattr(compound, field):
                    setattr(compound, field, str(resolve_workspace_path(base / path, request.workspace_root)))
            for field in ("cif_files", "spectra_1d_files", "spectra_2d_files"):
                values = [str(resolve_workspace_path(base / path, request.workspace_root)) for path in getattr(compound, field)]
                setattr(compound, field, values)

    if request.only:
        wanted = set(request.only)
        compounds = [compound for compound in compounds if compound.number in wanted]

    return {"input_compounds": compounds}

