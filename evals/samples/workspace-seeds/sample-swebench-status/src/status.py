ALIASES = {
    "done": "done",
    "running": "running",
}


def normalize_status(value: str) -> str:
    key = value.strip().lower()
    if key not in ALIASES:
        raise ValueError(f"Unknown status: {value}")
    return ALIASES[key]
