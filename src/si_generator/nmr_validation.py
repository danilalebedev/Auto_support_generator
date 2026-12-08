from __future__ import annotations

import re

from rdkit import Chem

from .chemistry import parse_formula
from .domain.elemental_analysis import DEFAULT_ELEMENTS, calculate_elemental_analysis_block, found_from_block
from .domain.massspec import calculate_hrms, hrms_adduct_text, hrms_found_text, parse_mz_value
from .domain.types import Issue
from .domain.compound import Compound


ACS_ORGANIC_LETTERS_HRMS_TOLERANCE_PPM = 5.0
ACS_ORGANIC_LETTERS_EA_TOLERANCE_PERCENT = 0.4


def validate_support(compounds: list[Compound]) -> None:
    _reset_validation(compounds)
    validate_nmr_counts(compounds)
    validate_hrms(compounds)
    validate_elemental_analysis(compounds)


def validate_nmr_counts(compounds: list[Compound]) -> None:
    for compound in compounds:
        if not compound.formula:
            continue

        try:
            formula = parse_formula(compound.formula)
        except ValueError as exc:
            _append_validation_issue(compound, "FORMULA_CHECK_FAILED", f"Formula could not be checked: {exc}")
            continue
        expected_h = formula.get("H", 0)
        expected_c = formula.get("C", 0)
        expected_c_signals = expected_c13_signal_count(compound.smiles, expected_c)

        if compound.h1_nmr:
            found_h = count_h_from_1h_nmr(compound.h1_nmr)
            if found_h != expected_h:
                _append_validation_issue(
                    compound, "NMR_H_COUNT_MISMATCH", f"H expected {expected_h}, found {found_h}",
                    expected=expected_h, found=found_h, unit="H",
                )
                if _looks_mnova_nmr_source(compound, "1H"):
                    _append_validation_issue(
                        compound,
                        "MNOVA_1H_REPORT_REVIEW_REQUIRED",
                        "1H NMR was extracted from Mnova and the integral count does not match the formula.",
                        detail=(
                            "Check Mnova auto integration/multiplet analysis for this compound. "
                            "If weak impurity peaks or merged multiplets were picked, adjust 1H threshold/baseline settings "
                            "or edit the single-spectrum .mnova file manually."
                        ),
                        append_warning=False,
                    )

        if compound.c13_nmr:
            found_c = count_c_from_13c_nmr(compound.c13_nmr)
            if expected_c_signals < expected_c:
                found_c = _count_13c_peak_items(
                    _strip_delta_prefix(_normalize_chem_letters(compound.c13_nmr)),
                    count_assignments=False,
                )
            if found_c < expected_c_signals:
                _append_validation_issue(
                    compound,
                    "NMR_C_COUNT_MISMATCH",
                    _c13_count_mismatch_text(expected_c, expected_c_signals, found_c),
                    expected=expected_c_signals, found=found_c, unit="signals",
                )
                if _looks_mnova_nmr_source(compound, "13C"):
                    _append_validation_issue(
                        compound,
                        "MNOVA_13C_REPORT_REVIEW_REQUIRED",
                        "13C NMR was extracted from Mnova and fewer carbon signals were found than expected.",
                        detail=(
                            "Check 13C peak picking range/threshold and solvent suppression. "
                            "Carbonyl or high-shift signals may have been missed, or weak noise peaks may need filtering."
                        ),
                        append_warning=False,
                    )
            elif found_c > expected_c_signals and not _allows_heteronuclear_split_overcount(
                formula,
                expected_c_signals,
                found_c,
            ):
                _append_validation_issue(
                    compound,
                    "NMR_C_COUNT_MISMATCH",
                    _c13_count_mismatch_text(expected_c, expected_c_signals, found_c),
                    expected=expected_c_signals, found=found_c, unit="signals",
                )
                if _looks_mnova_nmr_source(compound, "13C"):
                    _append_validation_issue(
                        compound,
                        "MNOVA_13C_REPORT_REVIEW_REQUIRED",
                        "13C NMR was extracted from Mnova and more carbon signals were found than expected.",
                        detail=(
                            "Check 13C peak threshold and solvent/impurity peak filtering. "
                            "Increase the 13C threshold if weak impurity or noise peaks were included."
                        ),
                        append_warning=False,
                    )


def validate_hrms(
    compounds: list[Compound],
    tolerance_ppm: float = ACS_ORGANIC_LETTERS_HRMS_TOLERANCE_PPM,
) -> None:
    for compound in compounds:
        found_text = hrms_found_text(compound.hrms, compound.hrms_found)
        if not compound.formula or not found_text:
            continue
        try:
            calcd = compound.hrms_calculated or float(compound.hrms.get("calculated_mz") or 0) or calculate_hrms(compound.formula, hrms_adduct_text(compound.hrms, compound.hrms_adduct)).calculated_mz
            found = parse_mz_value(found_text)
        except (ValueError, TypeError):
            _append_validation_issue(compound, "HRMS_CHECK_FAILED", "HRMS could not be checked")
            continue
        error_ppm = abs(found - calcd) / calcd * 1_000_000
        if error_ppm > tolerance_ppm:
            _append_validation_issue(
                compound,
                "HRMS_MISMATCH",
                (
                    f"HRMS calcd {calcd:.4f}, found {found:.4f} "
                    f"(error {error_ppm:.1f} ppm; limit {tolerance_ppm:g} ppm)"
                ),
                expected=calcd, found=found, unit="m/z",
            )


def validate_elemental_analysis(
    compounds: list[Compound],
    tolerance_percent: float = ACS_ORGANIC_LETTERS_EA_TOLERANCE_PERCENT,
) -> None:
    for compound in compounds:
        if not compound.formula or not compound.elemental_analysis:
            continue
        if compound.elemental_analysis.get("skip"):
            continue
        found = found_from_block(compound.elemental_analysis)
        if not found:
            continue
        try:
            block = calculate_elemental_analysis_block(compound.formula, found=found)
        except ValueError as exc:
            _append_validation_issue(compound, "ELEMENTAL_ANALYSIS_CHECK_FAILED", f"Elemental analysis could not be checked: {exc}")
            continue
        compound.elemental_analysis = block
        for element, found_value in block.get("found", {}).items():
            calculated_value = block.get("calculated", {}).get(element)
            if calculated_value is None:
                _append_validation_issue(compound, "ELEMENTAL_ANALYSIS_UNEXPECTED_ELEMENT", f"EA {element} found {found_value:.2f}, but {element} is absent from formula")
                continue
            deviation_percent = round(abs(found_value - calculated_value), 2)
            if deviation_percent > tolerance_percent:
                _append_validation_issue(
                    compound, "ELEMENTAL_ANALYSIS_MISMATCH",
                    f"EA {element} calcd {calculated_value:.2f}, found {found_value:.2f}",
                    expected=calculated_value, found=found_value, unit="%",
                )
        for element in block.get("calculated", {}):
            if element in DEFAULT_ELEMENTS and element not in block.get("found", {}):
                _append_validation_issue(compound, "ELEMENTAL_ANALYSIS_MISSING_ELEMENT", f"EA {element} is missing from found values")


def _reset_validation(compounds: list[Compound]) -> None:
    for compound in compounds:
        compound.nmr_check_warning = ""
        compound.validation_issues = []


def _append_validation_issue(
    compound: Compound, code: str, text: str, *, detail: str = "", append_warning: bool = True,
    expected: float | None = None, found: float | None = None, unit: str = "",
) -> None:
    issue: Issue = {
        "code": code,
        "severity": "warning",
        "message": text,
        "compound_id": compound.id or compound.number,
    }
    if detail:
        issue["detail"] = detail
    if expected is not None and found is not None:
        issue.update(expected=expected, found=found, unit=unit)
    compound.validation_issues.append(issue)
    if append_warning:
        _append_warning(compound, text)


def _append_warning(compound: Compound, text: str) -> None:
    if compound.nmr_check_warning:
        compound.nmr_check_warning += "; " + text
    else:
        compound.nmr_check_warning = text


def count_h_from_1h_nmr(text: str) -> int:
    text = _normalize_chem_letters(text)
    # Match integral labels like "1H", "2H", including "2H+2H".
    total = 0
    for match in re.finditer(r"(?<![A-Za-z0-9.])(\d+)\s*H\b", text, flags=re.IGNORECASE):
        total += int(match.group(1))
    return total


def count_c_from_13c_nmr(text: str) -> int:
    text = _normalize_chem_letters(text)
    data = _strip_delta_prefix(text)
    assignments = _top_level_parens(data)
    assigned_count = sum(_count_c_assignment(env) for env in assignments)
    if assigned_count:
        return assigned_count
    return _count_13c_peak_items(data)


def expected_c13_signal_count(smiles: str, formula_carbon_count: int) -> int:
    """Apply graph-symmetry correction only to isolated phenyl rings.

    Symmetric aliphatic and other non-phenyl carbons are deliberately counted
    individually. Their apparent equivalence is too often removed by local
    stereochemistry or conformation that is not represented in the input graph.
    """
    if not smiles or formula_carbon_count <= 0:
        return formula_carbon_count
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return formula_carbon_count
    carbon_atoms = [atom for atom in molecule.GetAtoms() if atom.GetAtomicNum() == 6]
    if len(carbon_atoms) != formula_carbon_count:
        return formula_carbon_count
    symmetry_classes = Chem.CanonicalRankAtoms(
        molecule,
        breakTies=False,
        includeChirality=True,
        includeIsotopes=True,
        includeAtomMaps=False,
    )
    rings = molecule.GetRingInfo().AtomRings()
    ring_memberships = {
        atom.GetIdx(): sum(atom.GetIdx() in ring for ring in rings)
        for atom in molecule.GetAtoms()
    }
    phenyl_carbons: set[int] = set()
    for ring in rings:
        if len(ring) != 6:
            continue
        if not all(
            molecule.GetAtomWithIdx(index).GetAtomicNum() == 6
            and molecule.GetAtomWithIdx(index).GetIsAromatic()
            and ring_memberships[index] == 1
            for index in ring
        ):
            continue
        phenyl_carbons.update(ring)

    if not phenyl_carbons:
        return formula_carbon_count
    non_phenyl_count = len(carbon_atoms) - len(phenyl_carbons)
    phenyl_signal_count = len({symmetry_classes[index] for index in phenyl_carbons})
    return non_phenyl_count + phenyl_signal_count


def _c13_count_mismatch_text(formula_carbons: int, expected_signals: int, found_signals: int) -> str:
    if expected_signals < formula_carbons:
        return (
            f"C signals expected {expected_signals} after phenyl-ring symmetry correction "
            f"({formula_carbons} C atoms in formula), found {found_signals}"
        )
    return f"C expected {expected_signals}, found {found_signals}"


def _allows_heteronuclear_split_overcount(formula: dict[str, int], expected_c: int, found_c: int) -> bool:
    """Avoid false positives for plain 13C lists where C-F couplings split peaks.

    Mnova often exports fluorinated 13C spectra as raw peak positions instead of
    chemical-carbon assignments. Several carbons can appear as doublets, so the
    peak count may exceed the formula carbon count even when no carbon is
    missing. Missing-carbon checks stay strict because those are the actionable
    SI errors this validator is meant to catch.
    """

    fluorines = formula.get("F", 0)
    if fluorines <= 0 or expected_c <= 0:
        return False
    return found_c <= expected_c * (fluorines + 1)


def _count_c_assignment(env: str) -> int:
    env = re.sub(r"\b\d+J[^,)]*", "", env)

    plain = re.search(r"\b(\d+)\s*C\b", env, flags=re.IGNORECASE)
    if plain:
        return int(plain.group(1))

    total = 0
    for raw_token in env.split(","):
        token = raw_token.strip()
        if not token:
            continue

        mult_match = re.match(r"(\d+)\s*[xX*]\s*(.+)", token)
        if mult_match:
            mult = int(mult_match.group(1))
            body = mult_match.group(2)
        else:
            mult = 1
            body = token

        body_upper = body.upper()
        if "CO2ME" in body_upper or "CO2CH3" in body_upper or "ME" in body_upper:
            total += mult
            continue

        matches = re.findall(r"C(?!O2ME|O2CH3)", body_upper)
        total += mult * len(matches)

    return total


def _count_13c_peak_items(data: str, *, count_assignments: bool = True) -> int:
    total = 0
    for item in _split_top_level_commas(data):
        item = item.strip()
        if not re.match(r"^-?\d+(?:\.\d+)?\b", item):
            continue
        mult = 1
        mult_match = re.search(r"\(\s*(\d+)\s*C\b", item, flags=re.IGNORECASE)
        if mult_match and count_assignments:
            mult = int(mult_match.group(1))
        total += mult
    return total


def _strip_delta_prefix(text: str) -> str:
    text = re.sub(r"^.*?\u03b4\s*=?\s*", "", text)
    return re.sub(r"^\s*=?\s*", "", text)


def _top_level_parens(text: str) -> list[str]:
    result: list[str] = []
    depth = 0
    start = None
    for index, char in enumerate(text):
        if char == "(":
            if depth == 0:
                start = index + 1
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                result.append(text[start:index])
                start = None
    return result


def _split_top_level_commas(text: str) -> list[str]:
    result = []
    depth = 0
    start = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1
        elif char == "," and depth == 0:
            result.append(text[start:index])
            start = index + 1
    result.append(text[start:])
    return [item for item in result if item.strip()]


def _looks_mnova_nmr_source(compound: Compound, nucleus: str) -> bool:
    if nucleus == "1H":
        return bool(compound.h1_spectrum_path or compound.h1_mnova_path or compound.h1_image_path or compound.mnova_path)
    return bool(compound.c13_spectrum_path or compound.c13_mnova_path or compound.c13_image_path or compound.mnova_path)


def _normalize_chem_letters(text: str) -> str:
    return text.translate(str.maketrans({"С": "C", "с": "c", "Н": "H", "н": "h"}))
