from __future__ import annotations


def build_classify_sample(lines: list[str], limit: int = 180) -> str:
    sample = lines[:limit]
    tail = len(lines) - limit
    footer = f"\n... ещё {tail} строк ..." if tail > 0 else ""
    return "\n".join(sample) + footer
