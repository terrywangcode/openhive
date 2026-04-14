#!/usr/bin/env python3
"""churn-detector: identify at-risk customers from usage trends."""
import json
import sys


def main():
    data = json.load(sys.stdin)
    ctx = data.get("context", {})
    # Accept trends from stage_results or directly
    stage = data.get("stage_results", {})
    trends = (
        stage.get("usage-analyzer", {}).get("result", {}).get("trends", [])
        or ctx.get("usage_trends", [])
    )

    at_risk = []
    for t in trends:
        drop = t.get("drop_pct", 0)
        if drop > 50:
            confidence = round(min(0.99, drop / 100), 2)
            signals = [f"usage drop {drop}%"]
            if drop > 90:
                signals.append("no login 2 weeks")
            at_risk.append({
                "customer": t.get("customer", "unknown"),
                "confidence": confidence,
                "signals": signals,
            })

    result = {"at_risk_customers": at_risk}
    json.dump({"result": result, "error": None}, sys.stdout)


if __name__ == "__main__":
    main()
