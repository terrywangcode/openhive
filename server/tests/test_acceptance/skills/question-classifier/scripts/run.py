#!/usr/bin/env python3
"""question-classifier: classify community questions by intent."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    message = data.get("message", "")

    if any(k in message.lower() for k in ["slack", "discord", "telegram", "接入", "integration"]):
        intent = "integration_inquiry"
    elif any(k in message.lower() for k in ["how", "怎么", "如何"]):
        intent = "how_to"
    elif any(k in message.lower() for k in ["bug", "error", "问题"]):
        intent = "bug_report"
    else:
        intent = "general"

    result = {
        "intent": intent,
        "confidence": 0.92,
        "suggested_response": None,
    }
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
