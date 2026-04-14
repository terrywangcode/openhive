#!/usr/bin/env python3
"""changelog-writer: generate changelog markdown from PR list."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    ctx = data.get("context", {})
    prs = ctx.get("prs", data.get("message", "").split(","))
    period = ctx.get("period", "current")

    items = "\n".join(f"- {pr.strip()}" for pr in prs if pr.strip())
    changelog = f"## Changelog ({period})\n\n### Changes\n{items}\n"

    result = {
        "changelog_markdown": changelog,
        "highlights": [pr.strip() for pr in prs[:3] if pr.strip()],
    }
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
