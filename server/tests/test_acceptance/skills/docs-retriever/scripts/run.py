#!/usr/bin/env python3
"""docs-retriever: search documentation by query keywords."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    query = data.get("message", "") or json.dumps(data.get("context", {}))

    # Deterministic doc lookup
    sections = []
    if "slack" in query.lower() or "channel" in query.lower():
        sections.append("## Channels\nOpenHive currently supports Feishu as the baseline integration.")
    if "install" in query.lower() or "setup" in query.lower():
        sections.append("## Getting Started\nClone the repo, run docker compose up -d postgres.")
    if not sections:
        sections.append("## Overview\nOpenHive is an agent platform for business operations.")

    result = {
        "relevant_sections": sections,
        "source_urls": ["docs/CHANNELS.md"],
    }
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
