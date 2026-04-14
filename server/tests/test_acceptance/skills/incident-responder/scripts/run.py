#!/usr/bin/env python3
"""incident-responder: classify incidents and suggest runbook steps."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    alert = data.get("message", "")

    if any(k in alert.lower() for k in ["db", "database", "连接池", "connection"]):
        category = "database"
        steps = ["Check active connections", "Kill idle sessions", "Restart pool"]
    elif any(k in alert.lower() for k in ["oom", "memory", "内存"]):
        category = "memory"
        steps = ["Check memory usage", "Identify leak source", "Restart service"]
    else:
        category = "unknown"
        steps = ["Collect logs", "Identify root cause", "Escalate"]

    severity = "P0" if any(k in alert.lower() for k in ["爆", "crash", "down", "超时"]) else "P1"

    result = {
        "severity": severity,
        "category": category,
        "runbook_steps": steps,
        "escalation": "Notify Keeper + Queen immediately",
    }
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
