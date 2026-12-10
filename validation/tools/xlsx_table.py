"""Minimal read-only XLSX table reader, standard library only.

validation/requirements.txt lists numpy and scipy but neither is installed in
this environment, and the deposit's workbooks have to be readable anyway. Rather
than add a dependency for one flat table, this module reads the OOXML package
directly: an XLSX is a ZIP of XML, and the parts needed for a rectangular sheet
are workbook.xml (sheet order), its rels (sheet file names), sharedStrings.xml
and the sheet XML itself.

Deliberately narrow:

  * first worksheet only — every workbook in this deposit has exactly one;
  * values only, no formulas, no styling, no merged-cell expansion;
  * cell types handled: shared string, inline string, formula string, boolean,
    number. Anything else becomes its raw text rather than raising, because a
    surprising cell type should degrade a column, not kill a run.

The row/column geometry is preserved: a sparse row is padded with None up to the
widest cell seen in that row, and rows are padded to the widest row. Callers that
need "the cell at column 5 of row 9" get it.

Usage:
    from validation.tools.xlsx_table import read_first_sheet
    rows = read_first_sheet("data/raw/.../BW25113_GrowthDataEvaluation.xlsx")
    header, data = rows[0], rows[1:]
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkg": "http://schemas.openxmlformats.org/package/2006/relationships",
}

_CELL_REFERENCE = re.compile(r"^([A-Z]+)(\d+)$")


def _column_index(reference: str) -> int:
    """'A1' -> 0, 'AB12' -> 27. Bijective base-26, which is what Excel uses."""
    match = _CELL_REFERENCE.match(reference)
    if not match:
        raise ValueError(f"unreadable cell reference {reference!r}")
    letters = match.group(1)
    index = 0
    for letter in letters:
        index = index * 26 + (ord(letter) - ord("A") + 1)
    return index - 1


def _text_of(element) -> str:
    """Concatenate every <t> under the element, including rich-text runs."""
    return "".join(node.text or "" for node in element.iter(f"{{{_NS['main']}}}t"))


def _shared_strings(package: zipfile.ZipFile) -> list[str]:
    try:
        raw = package.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    root = ElementTree.fromstring(raw)
    return [_text_of(item) for item in root.findall("main:si", _NS)]


def _first_sheet_path(package: zipfile.ZipFile) -> str:
    workbook = ElementTree.fromstring(package.read("xl/workbook.xml"))
    sheet = workbook.find("main:sheets/main:sheet", _NS)
    if sheet is None:
        raise ValueError("the workbook declares no worksheet")
    rel_id = sheet.get(f"{{{_NS['rel']}}}id")
    rels = ElementTree.fromstring(package.read("xl/_rels/workbook.xml.rels"))
    for relationship in rels.findall("pkg:Relationship", _NS):
        if relationship.get("Id") == rel_id:
            target = relationship.get("Target")
            # Targets are relative to xl/, and some writers prefix a slash.
            return target.lstrip("/") if target.startswith("/") else f"xl/{target}"
    raise ValueError(f"no relationship for sheet id {rel_id!r}")


def read_first_sheet(path: str | Path) -> list[list[object]]:
    """Return the first worksheet as a list of rows of cell values.

    Numbers come back as float, strings as str, empty cells as None. A row's
    length is the highest column index present plus one; all rows are padded to
    the widest row so that column indices are stable across rows.
    """
    with zipfile.ZipFile(Path(path)) as package:
        strings = _shared_strings(package)
        root = ElementTree.fromstring(package.read(_first_sheet_path(package)))

    rows: list[list[object]] = []
    width = 0
    for row_element in root.findall("main:sheetData/main:row", _NS):
        values: list[object] = []
        for cell in row_element.findall("main:c", _NS):
            reference = cell.get("r")
            if reference is None:
                index = len(values)
            else:
                index = _column_index(reference)
            while len(values) < index:
                values.append(None)
            cell_type = cell.get("t")
            if cell_type == "inlineStr":
                inline = cell.find("main:is", _NS)
                value: object = _text_of(inline) if inline is not None else None
            else:
                raw = cell.find("main:v", _NS)
                text = raw.text if raw is not None else None
                if text is None:
                    value = None
                elif cell_type == "s":
                    value = strings[int(text)]
                elif cell_type in ("str", "e"):
                    value = text
                elif cell_type == "b":
                    value = text == "1"
                else:
                    try:
                        value = float(text)
                    except ValueError:
                        value = text
            values.append(value)
        width = max(width, len(values))
        rows.append(values)

    for row in rows:
        while len(row) < width:
            row.append(None)
    return rows


def rows_as_dicts(rows: list[list[object]]) -> list[dict[str, object]]:
    """Header row plus data rows, with whitespace and newlines flattened.

    The composition workbook's headers contain literal newlines
    ("K2HPO4\\r\\n(mM)"), so a caller keying on the raw string never matches.

    Unnamed and duplicated headers are disambiguated rather than allowed to
    overwrite each other: the evaluation workbook has three blank header cells
    (columns H-J, the legend block), and a plain dict(zip(...)) would silently
    collapse all three into one key and lose two of them.
    """
    if not rows:
        return []
    header: list[str] = []
    seen: dict[str, int] = {}
    for index, name in enumerate(rows[0]):
        label = re.sub(r"\s+", " ", str(name)).strip() if name is not None else ""
        if not label:
            label = f"column{index + 1}"
        if label in seen:
            seen[label] += 1
            label = f"{label}.{seen[label]}"
        else:
            seen[label] = 1
        header.append(label)
    return [dict(zip(header, row)) for row in rows[1:]]
