"""Subprocess tests for the built-in starter document reader skills."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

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


def _write_docx(path: Path) -> None:
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">
  <Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>
  <Default Extension=\"xml\" ContentType=\"application/xml\"/>
  <Override
    PartName=\"/word/document.xml\"
    ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"
  />
</Types>
""",
        )
        archive.writestr(
            "_rels/.rels",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
  <Relationship
    Id=\"rId1\"
    Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\"
    Target=\"word/document.xml\"
  />
</Relationships>
""",
        )
        archive.writestr(
            "word/document.xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">
  <w:body>
    <w:p><w:r><w:t>Quarterly planning notes</w:t></w:r></w:p>
    <w:p><w:r><w:t>Revenue grew 15 percent.</w:t></w:r></w:p>
  </w:body>
</w:document>
""",
        )


def _write_xlsx(path: Path) -> None:
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">
  <Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>
  <Default Extension=\"xml\" ContentType=\"application/xml\"/>
  <Override
    PartName=\"/xl/workbook.xml\"
    ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"
  />
  <Override
    PartName=\"/xl/worksheets/sheet1.xml\"
    ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"
  />
  <Override
    PartName=\"/xl/sharedStrings.xml\"
    ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml\"
  />
</Types>
""",
        )
        archive.writestr(
            "_rels/.rels",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
  <Relationship
    Id=\"rId1\"
    Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\"
    Target=\"xl/workbook.xml\"
  />
</Relationships>
""",
        )
        archive.writestr(
            "xl/workbook.xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\">
  <sheets>
    <sheet name=\"Summary\" sheetId=\"1\" r:id=\"rId1\"/>
  </sheets>
</workbook>
""",
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
  <Relationship
    Id=\"rId1\"
    Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\"
    Target=\"worksheets/sheet1.xml\"
  />
</Relationships>
""",
        )
        archive.writestr(
            "xl/sharedStrings.xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<sst xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" count=\"4\" uniqueCount=\"4\">
  <si><t>Metric</t></si>
  <si><t>Value</t></si>
  <si><t>Revenue</t></si>
  <si><t>Growth</t></si>
</sst>
""",
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\">
  <sheetData>
    <row r=\"1\"><c r=\"A1\" t=\"s\"><v>0</v></c><c r=\"B1\" t=\"s\"><v>1</v></c><c r=\"C1\" t=\"s\"><v>3</v></c></row>
    <row r=\"2\"><c r=\"A2\" t=\"s\"><v>2</v></c><c r=\"B2\"><v>42</v></c><c r=\"C2\"><f>B2/100</f><v>0.42</v></c></row>
  </sheetData>
</worksheet>
""",
        )


def _write_pdf(path: Path) -> None:
    content = b"BT /F1 12 Tf 72 720 Td (OpenHive PDF sample) Tj T* (Local document summary) Tj ET"
    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >> endobj\n"
        + f"4 0 obj << /Length {len(content)} >> stream\n".encode("ascii")
        + content
        + b"\nendstream endobj\n"
        b"xref\n0 5\n0000000000 65535 f \n"
        b"trailer << /Root 1 0 R /Size 5 >>\nstartxref\n0\n%%EOF\n"
    )
    path.write_bytes(pdf)


@pytest.mark.parametrize(
    ("skill_name", "suffix", "writer", "needle"),
    [
        ("document-reader-pdf", ".pdf", _write_pdf, "OpenHive PDF sample"),
        ("document-reader-docx", ".docx", _write_docx, "Quarterly planning notes"),
        ("document-reader-xlsx", ".xlsx", _write_xlsx, "Revenue | 42"),
    ],
)
def test_document_reader_skills_extract_local_content(
    tmp_path: Path,
    skill_name: str,
    suffix: str,
    writer,
    needle: str,
) -> None:
    document_path = tmp_path / f"sample{suffix}"
    writer(document_path)

    payload = {
        "message": f"Read {document_path.name}",
        "context": {"file_path": str(document_path)},
        "config": {},
        "stage_results": {},
    }
    output = _run_skill(skill_name, payload)

    assert output["error"] is None
    assert needle in output["text"]
    assert output["result"]["document_type"] in {"pdf", "docx", "xlsx"}
    assert output["result"]["file_name"] == document_path.name


def test_document_reader_skill_rejects_missing_file_path(tmp_path: Path) -> None:
    output = _run_skill(
        "document-reader-pdf",
        {"message": "Read the PDF", "context": {}, "config": {}, "stage_results": {}},
    )

    assert output["result"] is None
    assert "file_path" in output["error"]


def test_excel_analysis_skill_profiles_xlsx_workbook(tmp_path: Path) -> None:
    document_path = tmp_path / "sample.xlsx"
    _write_xlsx(document_path)

    output = _run_skill(
        "excel-analysis",
        {"message": "Analyze spreadsheet", "context": {"file_path": str(document_path)}, "config": {}},
    )

    assert output["error"] is None
    analysis = output["result"]["analysis"]
    assert analysis["sheet_count"] == 1
    assert analysis["formula_count"] == 1
    assert analysis["sheets"][0]["header"] == ["Metric", "Value", "Growth"]
    value_profile = analysis["sheets"][0]["column_profiles"][1]
    assert value_profile["inferred_type"] == "number"
    assert value_profile["numeric"]["sum"] == 42


def test_tabular_labeling_skill_labels_financial_columns(tmp_path: Path) -> None:
    document_path = tmp_path / "sample.xlsx"
    _write_xlsx(document_path)

    output = _run_skill(
        "tabular-labeling",
        {"message": "Label columns", "context": {"file_path": str(document_path)}, "config": {}},
    )

    assert output["error"] is None
    labels = output["result"]["sheets"][0]["labels"]
    label_by_column = {item["column"]: item["label"] for item in labels}
    assert label_by_column["Metric"] == "financial_metric"
    assert label_by_column["Value"] == "numeric_metric"
    assert label_by_column["Growth"] == "numeric_metric"


def test_prompt_eval_rubric_skill_builds_reviewable_criteria() -> None:
    output = _run_skill(
        "prompt-eval-rubric",
        {
            "message": "Evaluate customer-support answers",
            "context": {"criteria": ["accuracy", "tone"]},
            "config": {},
        },
    )

    assert output["error"] is None
    rubric = output["result"]["rubric"]
    assert [item["criterion"] for item in rubric] == ["accuracy", "tone"]
    assert all(item["weight"] == 0.5 for item in rubric)


def test_prompt_regression_review_skill_flags_missing_expected_phrase() -> None:
    output = _run_skill(
        "prompt-regression-review",
        {
            "message": "Candidate answer",
            "context": {
                "baseline_output": "The answer cites source A and source B.",
                "candidate_output": "The answer cites source A.",
                "expected_phrases": ["source B"],
            },
            "config": {},
        },
    )

    assert output["error"] is None
    assert output["result"]["passed"] is False
    assert "Missing expected phrase: source B" in output["result"]["findings"][0]["message"]
