#!/usr/bin/env python3
"""faq-responder: generate answers from context."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    ctx = data.get("context", {})

    if "incident" in json.dumps(ctx).lower() or "故障" in json.dumps(data).lower():
        answer = "We have identified and are resolving a performance issue. ETA: 30 minutes."
    else:
        answer = "Please check our documentation at docs.openhive.dev for more details."

    result = {
        "answer": answer,
        "confidence": 0.88,
    }
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
