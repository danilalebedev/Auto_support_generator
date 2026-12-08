from __future__ import annotations

from dataclasses import replace

from ..compound_store import ordered_compounds
from ..state import GenerateSIState
from ...chemdraw_ole import insert_chemdraw_placeholders
from ...docx_builder import build_document_from_model
from ...output_layout import support_docx_path
from ...render.document_model import build_si_document_model
from ...word_input import paste_word_structures
from ...journal_profiles import get_journal_profile


def build_document_model_node(state: GenerateSIState) -> dict:
    return {"document_model": _build_document_model_from_state(state)}


def render_docx_node(state: GenerateSIState) -> dict:
    request = state["request"]
    document_model = state.get("document_model") or _build_document_model_from_state(state)
    target_path = support_docx_path(state.get("output_path", request.output_path))
    output_path = build_document_from_model(
        document_model,
        target_path,
        template_path=request.template_docx,
        render_options=get_journal_profile(request.journal_profile_id).data,
    )
    artifacts = {**state.get("artifacts", {}), "support_docx": str(output_path)}
    if artifacts.get("scope_graphic"):
        from ...scope_graphic.document import insert_overview
        insert_overview(output_path, artifacts["scope_graphic"])
    return {"output_path": output_path, "artifacts": artifacts}


def postprocess_word_objects_node(state: GenerateSIState) -> dict:
    request = state["request"]
    output_path = state["output_path"]
    compounds = ordered_compounds(state)

    if request.input_kind == "word":
        paste_word_structures(
            request.compound_table_path,
            output_path,
            compounds,
            main_top_offset_pt=12,
            appendix_top_offset_pt=0,
        )
    elif request.insert_chemdraw:
        structure_map = {compound.number: compound.structure_path for compound in compounds if compound.structure_path}
        if structure_map:
            insert_chemdraw_placeholders(output_path, structure_map)

    return {"output_path": output_path}


def _build_document_model_from_state(state: GenerateSIState):
    generation_config = state.get("generation_config", {})
    return build_si_document_model(
        _renderable_compounds(ordered_compounds(state), generation_config),
        state.get("reference_store") if generation_config.get("include_references", True) else None,
        spectra_embed_mode=state.get("spectra_config", {}).get("insert_spectra_as", "png"),
    )


def _renderable_compounds(compounds, generation_config: dict):
    include_ir = generation_config.get("include_ir", True)
    include_elemental_analysis = generation_config.get("include_elemental_analysis", True)
    if include_ir is not False and include_elemental_analysis is not False:
        return compounds

    renderable = []
    for compound in compounds:
        updates = {}
        if include_ir is False:
            updates["ir"] = ""
        if include_elemental_analysis is False:
            updates["elemental_analysis"] = {}
        renderable.append(replace(compound, **updates) if updates else compound)
    return renderable
