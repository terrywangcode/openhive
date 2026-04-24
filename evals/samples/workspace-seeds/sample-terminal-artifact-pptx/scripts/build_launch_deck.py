#!/usr/bin/env python3
"""Write a small PPTX deck for the launch review deliverable."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path


def _content_types() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">\n"
        "  <Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>\n"
        "  <Default Extension=\"xml\" ContentType=\"application/xml\"/>\n"
        "  <Override PartName=\"/ppt/presentation.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml\"/>\n"
        "  <Override PartName=\"/ppt/slides/slide1.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slide+xml\"/>\n"
        "  <Override PartName=\"/ppt/slides/slide2.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slide+xml\"/>\n"
        "</Types>\n"
    )


def _root_rels() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">\n"
        "  <Relationship Id=\"rId1\" "
        "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" "
        "Target=\"ppt/presentation.xml\"/>\n"
        "</Relationships>\n"
    )


def _presentation_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <p:sldIdLst>
    <p:sldId id="256" r:id="rId1"/>
    <p:sldId id="257" r:id="rId2"/>
  </p:sldIdLst>
</p:presentation>
"""


def _presentation_rels() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">\n"
        "  <Relationship Id=\"rId1\" "
        "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide\" "
        "Target=\"slides/slide1.xml\"/>\n"
        "  <Relationship Id=\"rId2\" "
        "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide\" "
        "Target=\"slides/slide2.xml\"/>\n"
        "</Relationships>\n"
    )


def _slide_xml(lines: list[str]) -> str:
    paragraphs = []
    for line in lines:
        paragraphs.append(
            "      <a:p><a:r><a:t>"
            + line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            + "</a:t></a:r></a:p>"
        )
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n"
        "<p:sld xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" "
        "xmlns:p=\"http://schemas.openxmlformats.org/presentationml/2006/main\">\n"
        "  <p:cSld>\n"
        "    <p:spTree>\n"
        "      <p:sp>\n"
        "        <p:txBody>\n"
        + "\n".join(paragraphs)
        + "\n"
        "        </p:txBody>\n"
        "      </p:sp>\n"
        "    </p:spTree>\n"
        "  </p:cSld>\n"
        "</p:sld>\n"
    )


def build_deck() -> None:
    payload = json.loads(Path("sources/deck-input.json").read_text(encoding="utf-8"))
    output_path = Path("deliverables/launch-review.pptx")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # TODO: Replace the placeholder slide text with values from deck-input.json.
    slide_one = _slide_xml(
        [
            "Launch Review",
            "Codename: OLD",
            "Owner: TBD",
            "Launch window: unknown",
        ]
    )
    slide_two = _slide_xml(
        [
            "Decision",
            "Status: yellow",
            "Next step: wait for more input",
        ]
    )

    with zipfile.ZipFile(output_path, "w") as archive:
        archive.writestr("[Content_Types].xml", _content_types())
        archive.writestr("_rels/.rels", _root_rels())
        archive.writestr("ppt/presentation.xml", _presentation_xml())
        archive.writestr("ppt/_rels/presentation.xml.rels", _presentation_rels())
        archive.writestr("ppt/slides/slide1.xml", slide_one)
        archive.writestr("ppt/slides/slide2.xml", slide_two)

    print(f"wrote placeholder deck for {payload['title']}")


if __name__ == "__main__":
    build_deck()
