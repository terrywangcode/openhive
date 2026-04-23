"""Subprocess tests for built-in local research skills."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from hive.skills.materialization import materialize_skill_copy

_SKILLS_ROOT = Path(__file__).parent.parent.parent / "skills" / "handlers"


def _run_skill(skill_name: str, payload: dict[str, object]) -> dict[str, object]:
    script = _SKILLS_ROOT / skill_name / "scripts" / "run.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _write_html(path: Path) -> None:
    path.write_text(
        """<!doctype html>
<html>
  <head>
    <title>Launch Console</title>
  </head>
  <body>
    <h1>MAPLE-DELTA</h1>
    <h2>Tariq 13:45 UTC</h2>
    <p>Status remains green.</p>
    <a href="/approve">Approve window</a>
  </body>
</html>
""",
        encoding="utf-8",
    )


def _write_pptx(path: Path) -> None:
    content_types = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">\n"
        "  <Default Extension=\"rels\" "
        "ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>\n"
        "  <Default Extension=\"xml\" ContentType=\"application/xml\"/>\n"
        "  <Override PartName=\"/ppt/presentation.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml\"/>\n"
        "  <Override PartName=\"/ppt/slides/slide1.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slide+xml\"/>\n"
        "  <Override PartName=\"/ppt/slides/slide2.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slide+xml\"/>\n"
        "</Types>\n"
    )
    package_rels = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\n"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">\n"
        "  <Relationship Id=\"rId1\" "
        "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" "
        "Target=\"ppt/presentation.xml\"/>\n"
        "</Relationships>\n"
    )
    presentation_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <p:sldIdLst>
    <p:sldId id="256" r:id="rId1"/>
    <p:sldId id="257" r:id="rId2"/>
  </p:sldIdLst>
</p:presentation>
"""
    presentation_rels = (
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
    slide_one = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:spTree>
      <p:sp><p:txBody><a:p><a:r><a:t>Launch Review</a:t></a:r></a:p></p:txBody></p:sp>
      <p:sp><p:txBody><a:p><a:r><a:t>Owner: Tariq</a:t></a:r></a:p></p:txBody></p:sp>
    </p:spTree>
  </p:cSld>
</p:sld>
"""
    slide_two = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:spTree>
      <p:sp><p:txBody><a:p><a:r><a:t>Launch window: 13:45 UTC</a:t></a:r></a:p></p:txBody></p:sp>
      <p:sp><p:txBody><a:p><a:r><a:t>Status: green</a:t></a:r></a:p></p:txBody></p:sp>
    </p:spTree>
  </p:cSld>
</p:sld>
"""
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", package_rels)
        archive.writestr("ppt/presentation.xml", presentation_xml)
        archive.writestr("ppt/_rels/presentation.xml.rels", presentation_rels)
        archive.writestr("ppt/slides/slide1.xml", slide_one)
        archive.writestr("ppt/slides/slide2.xml", slide_two)


def test_document_reader_html_extracts_title_headings_and_links(tmp_path: Path) -> None:
    html_path = tmp_path / "launch-console.html"
    _write_html(html_path)

    output = _run_skill(
        "document-reader-html",
        {
            "message": "Read the page",
            "context": {"file_path": str(html_path)},
            "config": {},
            "stage_results": {},
        },
    )

    assert output["error"] is None
    assert "Launch Console" in output["text"]
    assert "MAPLE-DELTA" in output["text"]
    assert "Approve window -> /approve" in output["text"]
    assert output["result"]["document_type"] == "html"


def test_document_reader_pptx_extracts_slide_text(tmp_path: Path) -> None:
    pptx_path = tmp_path / "launch-review.pptx"
    _write_pptx(pptx_path)

    output = _run_skill(
        "document-reader-pptx",
        {
            "message": "Read the deck",
            "context": {"file_path": str(pptx_path)},
            "config": {},
            "stage_results": {},
        },
    )

    assert output["error"] is None
    assert "[Slide 1]" in output["text"]
    assert "Owner: Tariq" in output["text"]
    assert "Launch window: 13:45 UTC" in output["text"]
    assert output["result"]["metadata"]["slide_count"] == 2


def test_document_reader_html_can_resolve_absolute_path_from_message(tmp_path: Path) -> None:
    html_path = tmp_path / "launch-console.html"
    _write_html(html_path)

    output = _run_skill(
        "document-reader-html",
        {
            "message": f"Read this exact file {html_path}",
            "context": {},
            "config": {},
            "stage_results": {},
        },
    )

    assert output["error"] is None
    assert "Launch Console" in output["text"]


def test_workspace_search_basic_finds_deterministic_hits(tmp_path: Path) -> None:
    corpus = tmp_path / "search-corpus"
    (corpus / "notes").mkdir(parents=True, exist_ok=True)
    (corpus / "notes" / "summary.txt").write_text(
        "Launch digest\nORBIT-LANTERN is the fallback code.\n",
        encoding="utf-8",
    )
    (corpus / "notes" / "status.md").write_text(
        "Status green\nMAPLE-DELTA confirmed.\n",
        encoding="utf-8",
    )

    output = _run_skill(
        "workspace-search-basic",
        {
            "message": "Search the workspace",
            "context": {"workspace_root": str(corpus), "query": "ORBIT-LANTERN", "limit": 3},
            "config": {},
            "stage_results": {},
        },
    )

    assert output["error"] is None
    assert output["result"]["hit_count"] == 1
    assert output["result"]["hits"][0]["path"] == "notes/summary.txt"
    assert output["result"]["hits"][0]["line_number"] == 2
    assert "ORBIT-LANTERN is the fallback code." in output["text"]


def test_workspace_search_basic_can_parse_workspace_root_and_query_from_message(tmp_path: Path) -> None:
    corpus = tmp_path / "search-corpus"
    (corpus / "notes").mkdir(parents=True, exist_ok=True)
    (corpus / "notes" / "summary.txt").write_text(
        "Launch digest\nORBIT-LANTERN is the fallback code.\n",
        encoding="utf-8",
    )

    output = _run_skill(
        "workspace-search-basic",
        {
            "message": f"Use workspace_root={corpus} and query=ORBIT-LANTERN",
            "context": {},
            "config": {},
            "stage_results": {},
        },
    )

    assert output["error"] is None
    assert output["result"]["hit_count"] == 1
    assert output["result"]["hits"][0]["path"] == "notes/summary.txt"


def test_materialized_workspace_search_skill_can_import_shared_helpers(tmp_path: Path) -> None:
    corpus = tmp_path / "search-corpus"
    (corpus / "notes").mkdir(parents=True, exist_ok=True)
    (corpus / "notes" / "summary.txt").write_text(
        "Launch digest\nORBIT-LANTERN is the fallback code.\n",
        encoding="utf-8",
    )
    project_root = tmp_path / "project"
    snapshot = materialize_skill_copy(
        project_root=project_root,
        agent_id="scout:proj1:room1",
        runtime_name="workspace-search-basic",
        source_dir=_SKILLS_ROOT / "workspace-search-basic",
    )

    script = project_root / snapshot.local_path / "scripts" / "run.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(
            {
                "message": f"Use workspace_root={corpus} and query=ORBIT-LANTERN",
                "context": {},
                "config": {},
                "stage_results": {},
            }
        ),
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["error"] is None
    assert output["result"]["hit_count"] == 1
