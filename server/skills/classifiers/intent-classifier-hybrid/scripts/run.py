"""intent-classifier-hybrid — rules-first + LLM-fallback intent classification.

Rules are configured at install time (config.rules); no business terms are
hardcoded here.  The LLM fallback is invoked only when no rule matches with
sufficient confidence.
"""

import json
import os
import sys


def classify_by_rules(text: str, rules: dict) -> tuple[str, float, str]:
    """Return (intent, confidence, matched_rule).

    Each rule is a list of keywords. Matches are substring checks on lower-cased text.
    The intent with the most keyword matches wins.
    """
    text_lower = text.lower()
    scores: dict[str, int] = {}

    for intent, keywords in rules.items():
        if not isinstance(keywords, list):
            continue
        count = sum(1 for kw in keywords if kw.lower() in text_lower)
        if count > 0:
            scores[intent] = count

    if not scores:
        return "unknown", 0.0, ""

    best_intent = max(scores, key=lambda k: scores[k])
    # Rough confidence: normalise by number of keywords in that rule
    total_kws = len(rules.get(best_intent, []))
    confidence = min(scores[best_intent] / max(total_kws, 1), 1.0)
    return best_intent, round(confidence, 2), best_intent


def classify_by_llm(text: str, intents: list[str], model: str) -> tuple[str, float]:
    """Call the Anthropic API to classify intent. Returns (intent, confidence)."""
    try:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            return "unknown", 0.0

        import anthropic

        client = anthropic.Anthropic(api_key=api_key)

        intents_str = ", ".join(intents)
        resp = client.messages.create(
            model=model,
            max_tokens=64,
            messages=[{
                "role": "user",
                "content": (
                    f"Classify this message into one of: {intents_str}.\n"
                    f"Message: {text[:500]}\n\n"
                    f"Reply with JSON only: {{\"intent\": \"<intent>\", \"confidence\": 0.0-1.0}}"
                ),
            }],
        )
        raw = resp.content[0].text.strip()
        # Extract JSON
        import re
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            result = json.loads(match.group())
            intent = result.get("intent", "unknown")
            if intent not in intents:
                intent = "unknown"
            return intent, float(result.get("confidence", 0.5))
    except Exception:
        # LLM fallback failed — return unknown
        pass

    return "unknown", 0.0


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"Invalid JSON input: {exc}"}))
        sys.exit(1)

    # Prefer normalised message from pre-processor if available
    stage_results = data.get("stage_results", {})
    pre = stage_results.get("pre-processor", {})
    text: str = pre.get("normalised_message") or data.get("message", "")

    config: dict = data.get("config", {})
    rules: dict = config.get("rules", {})
    llm_model: str = config.get("llm_model", "claude-haiku-4-5-20251001")
    llm_threshold: float = float(config.get("llm_threshold", 0.7))
    intents: list[str] = config.get("intents", ["query", "feedback", "report", "blocked", "unknown"])

    # Phase 1: rule matching
    intent, confidence, matched_rule = classify_by_rules(text, rules)

    method = "rules"

    # Phase 2: LLM fallback if rule confidence is below threshold
    if confidence < llm_threshold:
        llm_intent, llm_confidence = classify_by_llm(text, intents, llm_model)
        if llm_confidence >= llm_threshold:
            intent = llm_intent
            confidence = llm_confidence
            method = "llm"
            matched_rule = ""

    print(json.dumps({
        "intent": intent,
        "confidence": confidence,
        "method": method,
        "matched_rule": matched_rule,
        "error": None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
