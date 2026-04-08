#!/usr/bin/env python3
"""Scaffold a KB answer or audit from a markdown template."""

from __future__ import annotations

import argparse
from pathlib import Path


TEMPLATE_BY_KIND = {
    "answer": "answer-template.md",
    "audit": "audit-template.md",
}

OUTPUT_SUBDIR_BY_KIND = {
    "answer": "answers",
    "audit": "audits",
}

PLACEHOLDERS = {
    "answer": {
        "<Answer title>": "TODO: answer title",
        "<Question being answered>": "TODO: question",
        "<One-paragraph answer>": "TODO: concise answer",
        "<systems or repo areas covered>": "TODO: covered systems or repo areas",
        "<what is intentionally out of scope>": "TODO: out-of-scope note",
        "<path-to-kb-page-or-source>": "TODO: kb page or source path",
        "<path-to-code-or-doc>": "TODO: code or doc path",
        "<path-to-test-or-audit>": "TODO: test or audit path",
        "<main finding>": "TODO: main finding",
        "<supporting finding>": "TODO: supporting finding",
        "<important caveat>": "TODO: caveat",
        "<what is still unclear>": "TODO: uncertainty",
        "<what needs deeper verification>": "TODO: deeper verification need",
        "<follow-up question>": "TODO: follow-up question",
    },
    "audit": {
        "<Audit title>": "TODO: audit title",
        "<question or area 1>": "TODO: first audit question",
        "<question or area 2>": "TODO: second audit question",
        "<path-to-kb-page-or-source>": "TODO: kb page or source path",
        "<path-to-code-or-doc>": "TODO: code or doc path",
        "<path-to-test-or-audit>": "TODO: test or audit path",
        "<finding with concrete evidence>": "TODO: finding with evidence",
        "<risk or drift point>": "TODO: risk or drift point",
        "<low|medium|high>": "TODO: risk level",
        "<why>": "TODO: risk rationale",
        "<what was not verified>": "TODO: unverified area",
        "<what may still drift>": "TODO: drift concern",
        "<specific next action>": "TODO: next action",
    },
}


def _vendor_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _templates_root() -> Path:
    return _vendor_root() / "references" / "templates"


def _render_template(kind: str, title: str, question: str | None, scope: str | None) -> str:
    template = (_templates_root() / TEMPLATE_BY_KIND[kind]).read_text(encoding="utf-8")
    replacements = dict(PLACEHOLDERS[kind])
    if kind == "answer":
        replacements["<Answer title>"] = title
        if question:
            replacements["<Question being answered>"] = question
        if scope:
            replacements["<systems or repo areas covered>"] = scope
    else:
        replacements["<Audit title>"] = title
        if scope:
            replacements["<question or area 1>"] = scope
    for old, new in replacements.items():
        template = template.replace(old, new)
    return template


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=sorted(TEMPLATE_BY_KIND))
    parser.add_argument("slug", help="Output file slug without .md")
    parser.add_argument("--title", required=True, help="Document title")
    parser.add_argument("--question", help="Question text for answer scaffolds")
    parser.add_argument("--scope", help="Scope note used in the scaffold")
    parser.add_argument("--repo-root", default=".", help="Target repo root; defaults to current directory")
    parser.add_argument("--kb-root", default="kb", help="KB root relative to repo root; defaults to kb")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing file")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    kb_root = repo_root / args.kb_root
    out_dir = kb_root / "outputs" / OUTPUT_SUBDIR_BY_KIND[args.kind]
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{args.slug}.md"
    if out_path.exists() and not args.force:
        raise SystemExit(f"Refusing to overwrite existing file: {out_path}")

    content = _render_template(args.kind, args.title, args.question, args.scope)
    out_path.write_text(content + "\n", encoding="utf-8")
    print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
