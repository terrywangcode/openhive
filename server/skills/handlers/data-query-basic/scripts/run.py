"""data-query-basic — handle basic data queries via Keeper proxy API.

This skill NEVER accesses the DB directly.
All data access goes through the KEEPER_PROXY_URL environment variable.
"""

import json
import os
import sys


_DEFAULT_ALLOWED_QUERIES = ["signal_count", "top_items", "trend"]


def _infer_query_type(text: str, allowed: list[str]) -> str:
    text_lower = text.lower()
    if any(w in text_lower for w in ["趋势", "走势", "trend", "变化"]):
        return "trend" if "trend" in allowed else allowed[0]
    if any(w in text_lower for w in ["top", "最多", "最高", "排名", "前几"]):
        return "top_items" if "top_items" in allowed else allowed[0]
    return "signal_count" if "signal_count" in allowed else allowed[0]


def query_via_proxy(proxy_url: str, query_type: str, params: dict) -> dict:
    """Call the Keeper proxy API to fetch query results."""
    import urllib.error
    import urllib.request

    payload = json.dumps({"query_type": query_type, "params": params}).encode()
    req = urllib.request.Request(
        f"{proxy_url}/query",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.URLError as exc:
        return {"error": f"Proxy unavailable: {exc}"}
    except Exception as exc:
        return {"error": f"Query failed: {exc}"}


def format_result(query_type: str, data: dict) -> str:
    """Format raw proxy response into a human-readable reply."""
    if query_type == "signal_count":
        total = data.get("total", 0)
        flagged = data.get("flagged", data.get("signal_count", 0))
        pct = round(flagged / max(total, 1) * 100, 1)
        return f"共 {total} 条，其中重点信号 {flagged} 条 ({pct}%)"
    if query_type == "top_items":
        items = data.get("items", [])
        if not items:
            return "暂无相关条目。"
        lines = "\n".join(f"{i + 1}. {item.get('content', '')[:80]}" for i, item in enumerate(items[:5]))
        return f"重点条目 Top {len(items[:5])}：\n{lines}"
    if query_type == "trend":
        points = data.get("points", [])
        if not points:
            return "暂无趋势数据。"
        summary = ", ".join(f"{p.get('date', '?')}: {p.get('count', 0)}" for p in points[-7:])
        return f"近 7 天趋势：{summary}"
    return json.dumps(data, ensure_ascii=False)


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"Invalid JSON input: {exc}"}))
        sys.exit(1)

    stage_results = data.get("stage_results", {})
    pre = stage_results.get("pre-processor", {})
    text: str = pre.get("normalised_message") or data.get("message", "")

    config: dict = data.get("config", {})
    allowed_queries: list[str] = config.get("allowed_queries", list(_DEFAULT_ALLOWED_QUERIES))
    max_results: int = config.get("max_results", 20)
    proxy_url: str = config.get("proxy_url", os.environ.get("KEEPER_PROXY_URL", ""))

    query_type = _infer_query_type(text, allowed_queries)

    if not proxy_url:
        reply = format_result(
            query_type,
            {
                "total": 0,
                "flagged": 0,
                "items": [],
                "points": [],
                "_note": "KEEPER_PROXY_URL not configured",
            },
        )
        print(
            json.dumps(
                {
                    "result": "No proxy configured",
                    "query_type": query_type,
                    "reply": reply,
                    "error": None,
                },
                ensure_ascii=False,
            )
        )
        return

    raw = query_via_proxy(proxy_url, query_type, {"max_results": max_results})

    if raw.get("error"):
        print(json.dumps({"error": raw["error"], "query_type": query_type, "reply": ""}))
        return

    reply = format_result(query_type, raw)
    print(
        json.dumps(
            {
                "result": raw,
                "query_type": query_type,
                "reply": reply,
                "error": None,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
