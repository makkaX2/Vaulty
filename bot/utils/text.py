from __future__ import annotations

import html


def safe(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=False)
