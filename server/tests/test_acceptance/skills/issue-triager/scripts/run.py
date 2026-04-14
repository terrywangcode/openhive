#!/usr/bin/env python3
"""issue-triager: classify GitHub issues by category, severity, and component."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    body = data.get("message", "") + " " + json.dumps(data.get("context", {}))

    # Deterministic classification based on keywords
    severity = "high" if any(k in body.lower() for k in ["error", "crash", "fail", "无法"]) else "medium"
    component = "skill-system" if "skill" in body.lower() else "general"
    category = "bug" if any(k in body.lower() for k in ["error", "bug", "fix", "crash", "无法"]) else "feature"

    result = {
        "category": category,
        "severity": severity,
        "component": component,
        "suggested_labels": [category, component, "P1" if severity == "high" else "P2"],
    }
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
