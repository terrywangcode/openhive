"""Shared helpers for read-only local document reader skills."""

from __future__ import annotations

import re
import zlib
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import ZipFile

_ALLOWED_SUFFIXES = {
    "pdf": (".pdf",),
    "docx": (".docx",),
    "xlsx": (".xlsx",),
    "html": (".html", ".htm"),
    "pptx": (".pptx",),
}
_PDF_LITERAL_RE = re.compile(r"\((?:\\.|[^\\()])*\)")
_PDF_TJ_RE = re.compile(r"\[(.*?)\]\s*TJ", re.DOTALL)
_PDF_TJ_SINGLE_RE = re.compile(r"\((?:\\.|[^\\()])*\)\s*Tj", re.DOTALL)
_ABSOLUTE_PATH_RE = re.compile(r"(?:^|[\s'\"`=])(/[^\s'\"`]+)")


def resolve_document_path(payload: dict[str, Any], *, kind: str) -> Path:
    """Resolve the requested local file path from skill input."""
    raw_path = None
    for container_name in ("context", "config"):
        container = payload.get(container_name)
        if isinstance(container, dict):
            candidate = container.get("file_path")
            if isinstance(candidate, str) and candidate.strip():
                raw_path = candidate.strip()
                break
    expected_suffixes = _ALLOWED_SUFFIXES[kind]
    path = _resolve_candidate_path(raw_path, expected_suffixes=expected_suffixes)
    if path is None:
        path = _extract_path_from_payload(payload, expected_suffixes=expected_suffixes)
    if path is None:
        raise ValueError(
            "Provide context.file_path or config.file_path for the document reader skill."
        )
    return path


def build_document_response(
    *,
    path: Path,
    kind: str,
    text: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a bounded, human-readable result payload for one document."""
    normalized = _normalize_text(text)
    excerpt = normalized[:4000]
    lines = [line for line in normalized.splitlines() if line.strip()]
    preview_lines = lines[:6]
    summary = (
        f"Read {kind.upper()} file {path.name}. Extracted {len(lines)} non-empty lines and "
        f"{len(normalized)} characters of text."
    )
    if preview_lines:
        summary = f"{summary} Preview: {' | '.join(preview_lines[:3])}"

    return {
        "result": {
            "file_path": str(path),
            "file_name": path.name,
            "document_type": kind,
            "text": excerpt,
            "summary": summary,
            "line_count": len(lines),
            "character_count": len(normalized),
            "preview_lines": preview_lines,
            "metadata": metadata or {},
        },
        "summary": summary,
        "text": excerpt,
        "error": None,
    }


def extract_docx_text(path: Path) -> tuple[str, dict[str, Any]]:
    """Extract visible paragraph text from a DOCX document."""
    with ZipFile(path) as archive:
        try:
            document_xml = archive.read("word/document.xml")
        except KeyError as exc:  # pragma: no cover - malformed docx path
            raise ValueError("DOCX document is missing word/document.xml") from exc

    namespaces = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    root = ET.fromstring(document_xml)
    paragraphs: list[str] = []
    for paragraph in root.findall(".//w:p", namespaces):
        parts = [node.text or "" for node in paragraph.findall(".//w:t", namespaces)]
        joined = "".join(parts).strip()
        if joined:
            paragraphs.append(joined)

    return "\n".join(paragraphs), {"paragraph_count": len(paragraphs)}


def extract_xlsx_text(path: Path) -> tuple[str, dict[str, Any]]:
    """Extract sheet names and row text previews from an XLSX workbook."""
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

        sheet_blocks: list[str] = []
        sheet_count = 0
        row_count = 0
        for sheet in workbook.findall("main:sheets/main:sheet", namespaces):
            rel_id = sheet.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", "")
            sheet_name = sheet.attrib.get("name", f"Sheet{sheet_count + 1}")
            target = target_by_rel_id.get(rel_id, "")
            if not target:
                continue
            sheet_path = f"xl/{target}" if not target.startswith("xl/") else target
            sheet_xml = ET.fromstring(archive.read(sheet_path))
            rows: list[str] = []
            for row in sheet_xml.findall(".//main:sheetData/main:row", namespaces):
                values: list[str] = []
                for cell in row.findall("main:c", namespaces):
                    values.append(_read_xlsx_cell_value(cell, shared_strings, namespaces))
                rendered = " | ".join(value for value in values if value)
                if rendered:
                    rows.append(rendered)
            if rows:
                sheet_blocks.append(f"[{sheet_name}]\n" + "\n".join(rows[:20]))
            else:
                sheet_blocks.append(f"[{sheet_name}]")
            sheet_count += 1
            row_count += len(rows)

    return "\n\n".join(sheet_blocks), {"sheet_count": sheet_count, "row_count": row_count}


def extract_pdf_text(path: Path) -> tuple[str, dict[str, Any]]:
    """Best-effort text extraction for simple text PDFs used in starter flows."""
    raw_bytes = path.read_bytes()
    fragments: list[str] = []
    for stream_bytes in _iter_pdf_streams(raw_bytes):
        fragments.extend(_extract_pdf_fragments_from_bytes(stream_bytes))
    if not fragments:
        fragments.extend(_extract_pdf_fragments_from_bytes(raw_bytes))

    cleaned = _normalize_text("\n".join(fragment for fragment in fragments if fragment.strip()))
    return cleaned, {"fragment_count": len([fragment for fragment in fragments if fragment.strip()])}


def extract_html_text(path: Path) -> tuple[str, dict[str, Any]]:
    """Extract visible text, headings, and links from a local HTML page."""
    parser = _HTMLTextCollector()
    parser.feed(path.read_text(encoding="utf-8", errors="ignore"))
    parser.close()

    rendered_sections: list[str] = []
    if parser.title:
        rendered_sections.append(f"Title: {parser.title}")
    if parser.headings:
        rendered_sections.append("Headings:\n" + "\n".join(parser.headings[:10]))
    if parser.links:
        rendered_sections.append(
            "Links:\n"
            + "\n".join(f"{item['text']} -> {item['href']}" for item in parser.links[:10] if item["text"])
        )
    if parser.visible_text:
        rendered_sections.append("Visible text:\n" + "\n".join(parser.visible_text[:40]))

    rendered = _normalize_text("\n\n".join(rendered_sections))
    metadata = {
        "title": parser.title,
        "heading_count": len(parser.headings),
        "link_count": len(parser.links),
        "visible_text_count": len(parser.visible_text),
    }
    return rendered, metadata


def extract_pptx_text(path: Path) -> tuple[str, dict[str, Any]]:
    """Extract visible text from PPTX slides in stable slide order."""
    with ZipFile(path) as archive:
        slide_names = sorted(
            (
                name
                for name in archive.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            ),
            key=_slide_sort_key,
        )
        if not slide_names:
            raise ValueError("PPTX archive does not contain any slide XML parts.")

        slide_blocks: list[str] = []
        text_run_count = 0
        namespaces = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        for slide_index, slide_name in enumerate(slide_names, start=1):
            root = ET.fromstring(archive.read(slide_name))
            texts = [_normalize_text(node.text or "") for node in root.findall(".//a:t", namespaces)]
            lines = [item for item in texts if item]
            text_run_count += len(lines)
            block = f"[Slide {slide_index}]"
            if lines:
                block = block + "\n" + "\n".join(lines)
            slide_blocks.append(block)

    return "\n\n".join(slide_blocks), {"slide_count": len(slide_names), "text_run_count": text_run_count}


def _iter_pdf_streams(raw_bytes: bytes) -> list[bytes]:
    streams: list[bytes] = []
    marker = b"stream"
    end_marker = b"endstream"
    position = 0
    while True:
        start = raw_bytes.find(marker, position)
        if start < 0:
            break
        start += len(marker)
        if raw_bytes[start:start + 2] == b"\r\n":
            start += 2
        elif raw_bytes[start:start + 1] in {b"\r", b"\n"}:
            start += 1
        end = raw_bytes.find(end_marker, start)
        if end < 0:
            break
        streams.append(raw_bytes[start:end].strip(b"\r\n"))
        position = end + len(end_marker)
    return streams


def _extract_pdf_fragments_from_bytes(raw_bytes: bytes) -> list[str]:
    decoded_candidates = [raw_bytes]
    for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
        try:
            decoded_candidates.append(zlib.decompress(raw_bytes, wbits=wbits))
            break
        except zlib.error:
            continue

    fragments: list[str] = []
    for candidate in decoded_candidates:
        text = candidate.decode("latin-1", errors="ignore")
        for match in _PDF_TJ_SINGLE_RE.finditer(text):
            fragments.append(_decode_pdf_literal(match.group(0).rsplit(")", 1)[0] + ")"))
        for match in _PDF_TJ_RE.finditer(text):
            fragments.extend(_decode_pdf_literal(item.group(0)) for item in _PDF_LITERAL_RE.finditer(match.group(1)))
    return fragments


def _resolve_candidate_path(raw_path: str | None, *, expected_suffixes: tuple[str, ...]) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    path = Path(raw_path.strip()).expanduser()
    if not path.is_absolute():
        path = path.resolve()
    if not path.exists() or not path.is_file():
        return None
    if path.suffix.lower() not in expected_suffixes:
        return None
    return path


def _extract_path_from_payload(payload: dict[str, Any], *, expected_suffixes: tuple[str, ...]) -> Path | None:
    for text in _iter_strings(payload):
        for match in _ABSOLUTE_PATH_RE.finditer(text):
            path = _resolve_candidate_path(match.group(1), expected_suffixes=expected_suffixes)
            if path is not None:
                return path
    return None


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


def _decode_pdf_literal(token: str) -> str:
    inner = token[1:-1]
    result: list[str] = []
    index = 0
    while index < len(inner):
        char = inner[index]
        if char != "\\":
            result.append(char)
            index += 1
            continue
        index += 1
        if index >= len(inner):
            break
        escaped = inner[index]
        simple_map = {
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "b": "\b",
            "f": "\f",
            "(": "(",
            ")": ")",
            "\\": "\\",
        }
        if escaped in simple_map:
            result.append(simple_map[escaped])
            index += 1
            continue
        if escaped.isdigit():
            octal = escaped
            index += 1
            for _ in range(2):
                if index < len(inner) and inner[index].isdigit():
                    octal += inner[index]
                    index += 1
                else:
                    break
            result.append(chr(int(octal, 8)))
            continue
        result.append(escaped)
        index += 1
    return "".join(result)


def _read_shared_strings(archive: ZipFile) -> list[str]:
    try:
        xml_bytes = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []

    namespaces = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    root = ET.fromstring(xml_bytes)
    values: list[str] = []
    for item in root.findall("main:si", namespaces):
        text = "".join(node.text or "" for node in item.findall(".//main:t", namespaces))
        values.append(text)
    return values


def _read_xlsx_cell_value(cell: ET.Element, shared_strings: list[str], namespaces: dict[str, str]) -> str:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.findall("main:is/main:t", namespaces)).strip()
    value_node = cell.find("main:v", namespaces)
    if value_node is None or value_node.text is None:
        return ""
    value = value_node.text.strip()
    if not value:
        return ""
    if cell_type == "s":
        try:
            return shared_strings[int(value)]
        except (IndexError, ValueError):
            return value
    return value


def _normalize_text(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def _slide_sort_key(name: str) -> tuple[int, str]:
    match = re.search(r"slide(\d+)\.xml$", name)
    if match is None:
        return (0, name)
    return (int(match.group(1)), name)


class _HTMLTextCollector(HTMLParser):
    """Collect a bounded, human-readable representation of a local HTML page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.headings: list[str] = []
        self.visible_text: list[str] = []
        self.links: list[dict[str, str]] = []
        self._skip_depth = 0
        self._tag_stack: list[str] = []
        self._current_link_href = ""
        self._current_link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._tag_stack.append(tag)
        if tag in {"script", "style"}:
            self._skip_depth += 1
        if tag == "a":
            for key, value in attrs:
                if key == "href" and value:
                    self._current_link_href = value
                    break

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._current_link_href:
            text = _normalize_text(" ".join(self._current_link_text))
            self.links.append({"text": text, "href": self._current_link_href})
            self._current_link_href = ""
            self._current_link_text = []
        if tag in {"script", "style"} and self._skip_depth > 0:
            self._skip_depth -= 1
        if self._tag_stack:
            self._tag_stack.pop()

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = _normalize_text(data)
        if not text:
            return

        active_tag = self._tag_stack[-1] if self._tag_stack else ""
        if active_tag == "title" and not self.title:
            self.title = text
        if active_tag in {"h1", "h2", "h3"}:
            self.headings.append(text)
        self.visible_text.append(text)
        if self._current_link_href:
            self._current_link_text.append(text)
