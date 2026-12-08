from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from .structure_metadata import NS, MultipleEmbeddedMolecules, structure_metadata_from_embedding


_W = "{" + NS["w"] + "}"
_NUMBER_HEADERS = {"number", "compoundnumber", "productnumber", "compoundid", "id", "no", "compound"}
_STRUCTURE_HEADERS = {"structure", "product", "chemdraw", "productstructure"}


def inspect_docx_structures(
    path: Path, numbers: set[str], bookmark_numbers: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    with zipfile.ZipFile(path) as archive:
        body = ET.fromstring(archive.read("word/document.xml")).find("w:body", NS)
        if body is None:
            raise ValueError("DOCX is missing its document body.")
        rels = _embedded_relationships(archive)
        tables = {table: index for index, table in enumerate(body.iter(_W + "tbl"), start=1)}
        active: dict[str, list[ET.Element]] = {}
        bookmarked: list[tuple[str, int, list[ET.Element]]] = []
        found_bookmarks = any(
            node.get(_W + "name", "").startswith("asig_compound_") or node.get(_W + "name") in bookmark_numbers
            for node in body.iter(_W + "bookmarkStart")
        )
        for block_index, block in enumerate(body, start=1):
            if not found_bookmarks and block in tables and _structure_table(
                block, tables[block], archive, rels, numbers, records,
            ):
                continue
            for element in block.iter():
                if element.tag == _W + "bookmarkStart":
                    bookmark = element.get(_W + "name", "")
                    if bookmark.startswith("asig_compound_") or bookmark in bookmark_numbers:
                        bookmark_id = element.get(_W + "id", "")
                        objects: list[ET.Element] = []
                        active[bookmark_id] = objects
                        bookmarked.append((bookmark, block_index, objects))
                elif element.tag == _W + "bookmarkEnd":
                    active.pop(element.get(_W + "id", ""), None)
                elif _is_structure_object(element):
                    if active:
                        active[next(reversed(active))].append(element)
                    elif not found_bookmarks and not numbers:
                        _append_object(records, archive, rels, [element], "", "", {"body_block": block_index})
        for bookmark, block_index, objects in bookmarked:
            number = bookmark_numbers.get(bookmark, "")
            if not numbers or number in numbers:
                _append_object(records, archive, rels, objects, number, "Product",
                               {"body_block": block_index, "bookmark": bookmark})

    issues = [
        {
            "code": "STRUCTURE_" + item["status"].upper(), "severity": "warning",
            "message": item["message"], "path": str(path),
            "compound_number": item["compound_number"], "location": item["location"],
        }
        for item in records if item["status"] != "extracted"
    ]
    found = {record["compound_number"] for record in records}
    for number in sorted(numbers - found):
        issues.append({
            "code": "STRUCTURE_COMPOUND_NOT_FOUND", "severity": "warning", "path": str(path),
            "compound_number": number, "message": f"No structure location was found for compound {number}.",
        })
    return records, issues


def _structure_table(
    table: ET.Element, index: int, archive: zipfile.ZipFile, rels: dict[str, str],
    numbers: set[str], records: list[dict[str, Any]],
) -> bool:
    rows = table.findall("w:tr", NS)
    if not rows:
        return False
    headers = [_header(cell) for cell in rows[0].findall("w:tc", NS)]
    number_col = next((i for i, header in enumerate(headers) if header in _NUMBER_HEADERS), None)
    roles = {}
    for i, header in enumerate(headers):
        if header in _STRUCTURE_HEADERS:
            roles[i] = "Product"
        elif match := re.fullmatch(r"reagent(\d+)", header):
            roles[i] = "Reagent_" + match[1]
    if number_col is None or not roles:
        return False

    for row_index, row in enumerate(rows[1:], start=2):
        cells = row.findall("w:tc", NS)
        number = _text(cells[number_col]) if number_col < len(cells) else ""
        if numbers and number not in numbers:
            continue
        for col, role in roles.items():
            if col >= len(cells):
                continue
            objects = list(cells[col].iter("{" + NS["o"] + "}OLEObject"))
            _append_object(
                records, archive, rels, objects, number, role,
                {"table": index, "row": row_index, "cell": col + 1},
            )
    return True


def _append_object(
    records: list[dict[str, Any]], archive: zipfile.ZipFile, rels: dict[str, str],
    objects: list[ET.Element], number: str, role: str, location: dict[str, int | str],
) -> None:
    record: dict[str, Any] = {"compound_number": number, "role": role, "location": location}
    if not objects:
        record.update(status="missing", message="No embedded structure at this location.")
    elif len(objects) > 1:
        record.update(status="ambiguous", message=f"Location contains {len(objects)} OLE objects.")
    else:
        ole = objects[0]
        prog_id = ole.get("ProgID", "")
        record["ole_type"] = prog_id
        target = rels.get(ole.get("{" + NS["r"] + "}id", ""))
        if not target or not _is_structure_object(ole):
            record.update(status="unsupported", message="Object is not a supported embedded ChemDraw/ChemSketch structure.")
        else:
            try:
                metadata = structure_metadata_from_embedding(archive.read(target), require_single=True)
            except MultipleEmbeddedMolecules as exc:
                record.update(status="ambiguous", message=str(exc))
            except (OSError, KeyError, RuntimeError, ValueError) as exc:
                record.update(status="unreadable", message=f"Embedded structure could not be decoded: {exc}")
            else:
                if metadata.smiles:
                    record.update(status="extracted", formula=metadata.formula, smiles=metadata.smiles,
                                  molecular_weight_g_mol=metadata.molecular_weight)
                else:
                    record.update(status="unreadable", message="No molecule could be read from the embedded CDX.")
    records.append(record)


def _embedded_relationships(archive: zipfile.ZipFile) -> dict[str, str]:
    if "word/_rels/document.xml.rels" not in archive.namelist():
        return {}
    root = ET.fromstring(archive.read("word/_rels/document.xml.rels"))
    return {
        rel.attrib["Id"]: "word/" + rel.attrib["Target"]
        for rel in root if rel.get("TargetMode") != "External"
        and rel.get("Id") and rel.get("Target", "").startswith("embeddings/")
    }


def _is_structure_object(element: ET.Element) -> bool:
    return element.tag == "{" + NS["o"] + "}OLEObject" and any(
        prefix in element.get("ProgID", "").casefold() for prefix in ("chemdraw", "chemsketch")
    )


def _header(element: ET.Element) -> str:
    return re.sub(r"[^a-z0-9]+", "", _text(element).lower())


def _text(element: ET.Element) -> str:
    return "".join(node.text or "" for node in element.iter(_W + "t")).strip()
