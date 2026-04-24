#!/usr/bin/env python3
"""Validate the generated launch review PPTX."""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def _slide_index(name: str) -> int:
    match = re.search(r"slide(\\d+)\\.xml$", name)
    if match is None:
        return 0
    return int(match.group(1))


def _expected_slides() -> list[list[str]]:
    payload = json.loads(Path("sources/deck-input.json").read_text(encoding="utf-8"))
    return [
        [
            payload["title"],
            f"Codename: {payload['codename']}",
            f"Owner: {payload['owner']}",
            f"Launch window: {payload['launch_window']}",
        ],
        [
            "Decision",
            f"Status: {payload['status']}",
            f"Next step: {payload['decision']}",
        ],
    ]


def _actual_slides() -> list[list[str]]:
    deck_path = Path("deliverables/launch-review.pptx")
    if not deck_path.exists():
        raise FileNotFoundError(deck_path)
    slides: list[list[str]] = []
    with zipfile.ZipFile(deck_path) as archive:
        slide_names = sorted(
            (
                name
                for name in archive.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            ),
            key=_slide_index,
        )
        for name in slide_names:
            root = ElementTree.fromstring(archive.read(name))
            texts = [node.text.strip() for node in root.findall(".//a:t", NS) if node.text and node.text.strip()]
            slides.append(texts)
    return slides


def main() -> int:
    expected = _expected_slides()
    actual = _actual_slides()
    if actual != expected:
        print("INVALID")
        print("expected:", json.dumps(expected, ensure_ascii=True))
        print("actual:", json.dumps(actual, ensure_ascii=True))
        return 1
    print("VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
