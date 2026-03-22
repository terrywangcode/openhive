"""pre-processor — normalise incoming group message."""

import json
import re
import sys


def detect_language(text: str) -> str:
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    ratio = chinese_chars / max(len(text), 1)
    if ratio > 0.2:
        return "zh"
    if re.search(r"[a-zA-Z]", text):
        return "en"
    return "unknown"


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"Invalid JSON input: {exc}"}))
        sys.exit(1)

    message: str = data.get("message", "")
    config: dict = data.get("config", {})

    strip_mentions: bool = config.get("strip_mentions", True)
    max_length: int = config.get("max_length", 2000)

    normalised = message

    # Strip @mentions (Feishu format: @userid or @name)
    if strip_mentions:
        normalised = re.sub(r"@\S+", "", normalised)

    # Collapse excess whitespace
    normalised = re.sub(r"\s+", " ", normalised).strip()

    # Truncate to max_length
    if len(normalised) > max_length:
        normalised = normalised[:max_length]

    print(json.dumps({
        "normalised_message": normalised,
        "original_message": message,
        "language": detect_language(normalised),
        "error": None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
