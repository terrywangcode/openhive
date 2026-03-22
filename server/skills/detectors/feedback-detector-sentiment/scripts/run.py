"""feedback-detector-sentiment — classify and summarise user feedback."""

import json
import os
import sys


def detect_by_rules(text: str) -> tuple[str, str]:
    """Quick rule-based pre-classification. Returns (feedback_type, severity)."""
    text_lower = text.lower()

    # Common miss-report patterns (generic, not hardcoding domain terms)
    miss_patterns = ["漏了", "漏掉", "没抓到", "没有标", "missed"]
    fp_patterns = ["误判", "判错了", "不应该", "false positive", "wrong"]
    praise_patterns = ["好", "准", "厉害", "excellent", "great", "accurate"]

    if any(p in text_lower for p in miss_patterns):
        return "miss", "medium"
    if any(p in text_lower for p in fp_patterns):
        return "false_positive", "low"
    if any(p in text_lower for p in praise_patterns):
        return "praise", "low"
    return "other", "low"


def detect_by_llm(text: str, feedback_types: list[str], model: str) -> dict:
    """Use LLM for detailed feedback classification."""
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
        types_str = ", ".join(feedback_types)

        resp = client.messages.create(
            model=model,
            max_tokens=128,
            messages=[{
                "role": "user",
                "content": (
                    f"Classify this feedback message:\n\"{text[:400]}\"\n\n"
                    f"Choose feedback_type from: {types_str}\n"
                    f"Choose severity from: low, medium, high\n"
                    f"Provide a one-sentence summary in the same language as the message.\n\n"
                    f"Respond with JSON only: "
                    f"{{\"feedback_type\": \"...\", \"severity\": \"...\", \"summary\": \"...\"}}"
                ),
            }],
        )
        import re
        match = re.search(r"\{.*\}", resp.content[0].text.strip(), re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception:
        pass

    return {}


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
    model: str = config.get("model", "claude-haiku-4-5-20251001")
    feedback_types: list[str] = config.get(
        "feedback_types", ["miss", "false_positive", "correction", "praise", "other"]
    )

    # Rule-based pre-check
    fb_type, severity = detect_by_rules(text)

    # LLM for detailed classification
    llm_result = detect_by_llm(text, feedback_types, model)
    if llm_result:
        fb_type = llm_result.get("feedback_type", fb_type)
        severity = llm_result.get("severity", severity)
        summary = llm_result.get("summary", text[:100])
    else:
        summary = text[:100]

    print(json.dumps({
        "feedback_type": fb_type,
        "severity": severity,
        "summary": summary,
        "reply": "已记录，Keeper 会处理这条反馈。",
        "error": None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
