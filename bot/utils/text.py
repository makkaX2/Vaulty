from __future__ import annotations

import html


def safe(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=False)


def safe_limited(value: object, max_length: int) -> str:
    """Escape text without cutting through an HTML entity."""
    if max_length <= 0:
        return ""
    raw = str(value if value is not None else "")
    escaped_parts: list[str] = []
    used = 0
    truncated = False
    for char in raw:
        escaped = html.escape(char, quote=False)
        if used + len(escaped) > max_length:
            truncated = True
            break
        escaped_parts.append(escaped)
        used += len(escaped)
    if truncated and max_length > 1:
        while escaped_parts and used + 1 > max_length:
            used -= len(escaped_parts.pop())
        escaped_parts.append("…")
    return "".join(escaped_parts)
