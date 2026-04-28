"""Shared deterministic helpers for tabular starter skills."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import ZipFile

_ABSOLUTE_PATH_RE = re.compile(r"(?:^|[\s'\"`=])(/[^\s'\"`]+)")


@dataclass(frozen=True)
class TableData:
    """A bounded, normalized table preview."""

    name: str
    rows: tuple[tuple[str, ...], ...]
    formulas: tuple[str, ...] = ()


def resolve_tabular_path(payload: dict[str, Any], *, suffixes: tuple[str, ...] = (".xlsx", ".csv")) -> Path:
    """Resolve a local table path from context/config or a message mention."""

    raw_path = None
    for container_name in ("context", "config"):
        container = payload.get(container_name)
        if isinstance(container, dict):
            candidate = container.get("file_path")
            if isinstance(candidate, str) and candidate.strip():
                raw_path = candidate.strip()
                break

    path = _resolve_candidate_path(raw_path, suffixes=suffixes)
    if path is not None:
        return path

    for text in _iter_strings(payload):
        for match in _ABSOLUTE_PATH_RE.finditer(text):
            path = _resolve_candidate_path(match.group(1), suffixes=suffixes)
            if path is not None:
                return path

    raise ValueError("Provide context.file_path or config.file_path for a local .xlsx or .csv file.")


def load_tabular_tables(path: Path, *, max_rows_per_sheet: int = 200) -> tuple[TableData, ...]:
    """Load CSV or XLSX content into bounded table previews."""

    suffix = path.suffix.lower()
    if suffix == ".csv":
        return (_load_csv(path, max_rows=max_rows_per_sheet),)
    if suffix == ".xlsx":
        return _load_xlsx(path, max_rows_per_sheet=max_rows_per_sheet)
    raise ValueError(f"Unsupported table type: {suffix}")


def analyze_tables(tables: tuple[TableData, ...]) -> dict[str, Any]:
    """Return deterministic row/column/profile summaries for each table."""

    sheet_summaries: list[dict[str, Any]] = []
    total_rows = 0
    total_columns = 0
    formula_count = 0
    for table in tables:
        header, data_rows = split_header(table.rows)
        column_profiles = profile_columns(header, data_rows)
        total_rows += len(data_rows)
        total_columns += len(header)
        formula_count += len(table.formulas)
        sheet_summaries.append(
            {
                "name": table.name,
                "header": list(header),
                "row_count": len(data_rows),
                "column_count": len(header),
                "sample_rows": [list(row) for row in data_rows[:5]],
                "column_profiles": column_profiles,
                "formulas": list(table.formulas[:20]),
            }
        )

    return {
        "sheet_count": len(tables),
        "total_data_rows": total_rows,
        "total_columns": total_columns,
        "formula_count": formula_count,
        "sheets": sheet_summaries,
    }


def split_header(rows: tuple[tuple[str, ...], ...]) -> tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]:
    """Treat the first non-empty row as the header and normalize duplicates."""

    if not rows:
        return (), ()
    header_index = 0
    for index, row in enumerate(rows):
        if any(cell.strip() for cell in row):
            header_index = index
            break
    raw_header = rows[header_index]
    width = max((len(row) for row in rows), default=len(raw_header))
    header = tuple(_normalize_header(cell, index) for index, cell in enumerate(_pad_row(raw_header, width)))
    data_rows = tuple(_pad_row(row, width) for row in rows[header_index + 1 :] if any(cell.strip() for cell in row))
    return _deduplicate_headers(header), data_rows


def profile_columns(header: tuple[str, ...], data_rows: tuple[tuple[str, ...], ...]) -> list[dict[str, Any]]:
    """Infer simple column types and numeric stats from sampled rows."""

    profiles: list[dict[str, Any]] = []
    for index, name in enumerate(header):
        values = [row[index].strip() for row in data_rows if index < len(row) and row[index].strip()]
        numeric_values = [_parse_number(value) for value in values]
        parsed_numbers = [value for value in numeric_values if value is not None]
        inferred_type = "number" if values and len(parsed_numbers) >= max(1, int(len(values) * 0.75)) else "text"
        profile: dict[str, Any] = {
            "name": name,
            "inferred_type": inferred_type,
            "non_empty_count": len(values),
            "sample_values": values[:5],
        }
        if parsed_numbers:
            profile["numeric"] = {
                "min": min(parsed_numbers),
                "max": max(parsed_numbers),
                "sum": round(sum(parsed_numbers), 6),
                "average": round(sum(parsed_numbers) / len(parsed_numbers), 6),
            }
        profiles.append(profile)
    return profiles


def infer_column_label(name: str, sample_values: list[str], inferred_type: str) -> str:
    """Map a column profile to a stable semantic label."""

    haystack = " ".join([name, *sample_values]).lower()
    if any(token in haystack for token in ("date", "time", "month", "quarter", "year")):
        return "time_dimension"
    if any(token in haystack for token in ("id", "uuid", "sku", "code", "key")):
        return "identifier"
    if any(token in haystack for token in ("revenue", "sales", "cost", "price", "amount", "total", "$")):
        return "financial_metric"
    if any(token in haystack for token in ("count", "qty", "quantity", "units", "volume")):
        return "volume_metric"
    if any(token in haystack for token in ("rate", "ratio", "percent", "%", "score")):
        return "ratio_or_score"
    if inferred_type == "number":
        return "numeric_metric"
    return "categorical_dimension"


def _load_csv(path: Path, *, max_rows: int) -> TableData:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        rows = tuple(tuple(cell.strip() for cell in row) for _, row in zip(range(max_rows), reader, strict=False))
    return TableData(name=path.stem, rows=rows)


def _load_xlsx(path: Path, *, max_rows_per_sheet: int) -> tuple[TableData, ...]:
    with ZipFile(path) as archive:
        shared_strings = _read_shared_strings(archive)
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        namespaces = {
            "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
            "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
            "pkg": "http://schemas.openxmlformats.org/package/2006/relationships",
        }
        target_by_rel_id = {
            relation.attrib.get("Id", ""): relation.attrib.get("Target", "")
            for relation in rels.findall("pkg:Relationship", namespaces)
        }
        tables: list[TableData] = []
        for sheet in workbook.findall("main:sheets/main:sheet", namespaces):
            rel_id = sheet.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", "")
            sheet_name = sheet.attrib.get("name", f"Sheet{len(tables) + 1}")
            target = target_by_rel_id.get(rel_id, "")
            if not target:
                continue
            sheet_path = f"xl/{target}" if not target.startswith("xl/") else target
            rows, formulas = _read_xlsx_sheet(archive.read(sheet_path), shared_strings, namespaces, max_rows_per_sheet)
            tables.append(TableData(name=sheet_name, rows=tuple(rows), formulas=tuple(formulas)))
    return tuple(tables)


def _read_xlsx_sheet(
    xml_bytes: bytes,
    shared_strings: list[str],
    namespaces: dict[str, str],
    max_rows: int,
) -> tuple[list[tuple[str, ...]], list[str]]:
    root = ET.fromstring(xml_bytes)
    rows: list[tuple[str, ...]] = []
    formulas: list[str] = []
    for row_index, row in enumerate(root.findall(".//main:sheetData/main:row", namespaces)):
        if row_index >= max_rows:
            break
        values_by_index: dict[int, str] = {}
        for cell in row.findall("main:c", namespaces):
            column_index = _column_index(cell.attrib.get("r", ""))
            if column_index is None:
                column_index = len(values_by_index)
            formula = cell.find("main:f", namespaces)
            if formula is not None and formula.text:
                formulas.append(f"{cell.attrib.get('r', '?')}={formula.text.strip()}")
            values_by_index[column_index] = _read_xlsx_cell_value(cell, shared_strings, namespaces)
        if values_by_index:
            width = max(values_by_index) + 1
            rows.append(tuple(values_by_index.get(index, "") for index in range(width)))
    return rows, formulas


def _read_shared_strings(archive: ZipFile) -> list[str]:
    try:
        xml_bytes = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    namespaces = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    root = ET.fromstring(xml_bytes)
    values: list[str] = []
    for item in root.findall("main:si", namespaces):
        values.append("".join(node.text or "" for node in item.findall(".//main:t", namespaces)))
    return values


def _read_xlsx_cell_value(cell: ET.Element, shared_strings: list[str], namespaces: dict[str, str]) -> str:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.findall("main:is/main:t", namespaces)).strip()
    value_node = cell.find("main:v", namespaces)
    if value_node is None or value_node.text is None:
        formula = cell.find("main:f", namespaces)
        return f"={formula.text.strip()}" if formula is not None and formula.text else ""
    value = value_node.text.strip()
    if not value:
        return ""
    if cell_type == "s":
        try:
            return shared_strings[int(value)]
        except (IndexError, ValueError):
            return value
    return value


def _resolve_candidate_path(raw_path: str | None, *, suffixes: tuple[str, ...]) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    path = Path(raw_path.strip()).expanduser()
    if not path.is_absolute():
        path = path.resolve()
    if not path.exists() or not path.is_file():
        return None
    if path.suffix.lower() not in suffixes:
        return None
    return path


def _iter_strings(value: object):
    if isinstance(value, str):
        yield value
        return
    if isinstance(value, dict):
        for nested in value.values():
            yield from _iter_strings(nested)
        return
    if isinstance(value, list):
        for nested in value:
            yield from _iter_strings(nested)


def _normalize_header(value: str, index: int) -> str:
    normalized = re.sub(r"\s+", " ", value.strip())
    return normalized or f"column_{index + 1}"


def _deduplicate_headers(header: tuple[str, ...]) -> tuple[str, ...]:
    counts: dict[str, int] = {}
    result: list[str] = []
    for name in header:
        count = counts.get(name, 0) + 1
        counts[name] = count
        result.append(name if count == 1 else f"{name}_{count}")
    return tuple(result)


def _pad_row(row: tuple[str, ...], width: int) -> tuple[str, ...]:
    if len(row) >= width:
        return row
    return (*row, *("" for _ in range(width - len(row))))


def _parse_number(value: str) -> float | None:
    normalized = value.strip().replace(",", "").replace("$", "").replace("%", "")
    if not normalized:
        return None
    try:
        return float(normalized)
    except ValueError:
        return None


def _column_index(cell_ref: str) -> int | None:
    match = re.match(r"([A-Z]+)", cell_ref.upper())
    if match is None:
        return None
    index = 0
    for char in match.group(1):
        index = index * 26 + (ord(char) - ord("A") + 1)
    return index - 1
