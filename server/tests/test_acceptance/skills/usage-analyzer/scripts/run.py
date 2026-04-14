#!/usr/bin/env python3
"""usage-analyzer: analyze customer usage trends."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    ctx = data.get("context", {})
    usage_data = ctx.get("usage_data", [])

    trends = []
    anomalies = []
    for customer in usage_data:
        name = customer.get("customer", "unknown")
        weekly = customer.get("weekly_messages", [])
        if len(weekly) >= 2:
            first, last = weekly[0], weekly[-1]
            if first > 0:
                drop_pct = round((1 - last / first) * 100)
            else:
                drop_pct = 0
            trend = "declining" if drop_pct > 30 else "stable" if drop_pct < 10 else "moderate"
            trends.append({"customer": name, "trend": trend, "drop_pct": max(0, drop_pct)})
            if drop_pct > 80:
                anomalies.append(f"{name} usage dropped {drop_pct}% — possible churn")

    result = {"trends": trends, "anomalies": anomalies}
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
