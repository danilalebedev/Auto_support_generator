from __future__ import annotations

from typing import Any

from ..chemistry import parse_formula
from ..nmr_validation import validate_support
from .compound import Compound, compound_from_domain_dict
from .elemental_analysis import found_from_block
from .journal_validation import validate_compounds_for_journal
from .massspec import hrms_found_text
from .types import Issue


_ANALYTICAL_CODES = {
    "1H": ("NMR_H_COUNT_MISMATCH",),
    "13C": ("NMR_C_COUNT_MISMATCH",),
    "HRMS": ("HRMS_MISMATCH", "HRMS_CHECK_FAILED"),
    "elemental_analysis": (
        "ELEMENTAL_ANALYSIS_MISMATCH",
        "ELEMENTAL_ANALYSIS_MISSING_ELEMENT",
        "ELEMENTAL_ANALYSIS_UNEXPECTED_ELEMENT",
        "ELEMENTAL_ANALYSIS_CHECK_FAILED",
    ),
}
_MISSING = {"", "-", "--", "n/a", "na", "none", "\u2013", "\u2014"}


def check_saved_analytics(manifest: dict[str, Any]) -> tuple[list[Issue], list[dict[str, Any]]]:
    """Run the standard chemistry checks and report what each snapshot supports."""
    entries = manifest.get("compounds")
    if not isinstance(entries, dict):
        return [], []
    issues: list[Issue] = []
    coverage = []
    snapshots = []
    for compound_id, entry in entries.items():
        if not isinstance(entry, dict):
            continue
        number = str(entry.get("number") or "")
        snapshot = entry.get("domain_snapshot")
        compound = None
        if snapshot:
            try:
                compound = compound_from_domain_dict(snapshot)
            except (TypeError, ValueError, AttributeError) as exc:
                issues.append({
                    "code": "INVALID_COMPOUND_SNAPSHOT", "severity": "warning",
                    "compound_id": compound_id, "message": f"Saved compound data could not be read: {exc}",
                })
        if compound is not None:
            compound.id = compound_id
            compound.number = number or compound.number
            if not _present(compound.h1_nmr):
                compound.h1_nmr = ""
            if not _present(compound.c13_nmr):
                compound.c13_nmr = ""
            snapshots.append(compound)
        coverage.append((compound_id, number, compound))

    validate_support(snapshots)
    for compound in snapshots:
        issues.extend(compound.validation_issues)
    if snapshots:
        profile = manifest.get("journal_profile")
        profile_id = str(profile.get("id") or "organic.default") if isinstance(profile, dict) else "organic.default"
        try:
            issues.extend(validate_compounds_for_journal(snapshots, profile_id))
        except ValueError as exc:
            issues.append({"code": "JOURNAL_PROFILE_UNAVAILABLE", "severity": "warning", "message": str(exc)})

    return issues, [
        {
            "id": compound_id,
            "number": number or (compound.number if compound is not None else ""),
            "has_snapshot": compound is not None,
            "checks": _coverage(compound),
        }
        for compound_id, number, compound in coverage
    ]


def _coverage(compound: Compound | None) -> dict[str, str]:
    if compound is None:
        return dict.fromkeys(_ANALYTICAL_CODES, "insufficient_data")
    try:
        has_formula = bool(compound.formula and parse_formula(compound.formula))
    except ValueError:
        has_formula = False

    available = {
        "1H": _present(compound.h1_nmr),
        "13C": _present(compound.c13_nmr),
        "HRMS": _present(hrms_found_text(compound.hrms, compound.hrms_found)),
        "elemental_analysis": bool(found_from_block(compound.elemental_analysis)),
    }
    codes = {issue["code"] for issue in compound.validation_issues}
    checks = {}
    for name, check_codes in _ANALYTICAL_CODES.items():
        relevant = codes.intersection(check_codes)
        if name == "elemental_analysis" and compound.elemental_analysis.get("skip"):
            checks[name] = "skipped"
        elif not has_formula or not available[name] or any(code.endswith("_CHECK_FAILED") for code in relevant):
            checks[name] = "insufficient_data"
        else:
            checks[name] = "mismatch" if relevant else "passed"
    return checks


def _present(value: str) -> bool:
    return value.strip().casefold() not in _MISSING
