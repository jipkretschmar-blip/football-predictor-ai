"""Coverage summaries that preserve unknown and unavailable as distinct states."""
from collections import Counter


def summarize_statuses(rows):
    counts = Counter(row.get("status", "not_checked") for row in rows)
    return {key: counts.get(key, 0) for key in ("available", "empty", "not_available", "not_checked", "temporary_error", "invalid")}


def completeness_label(available, total):
    if total == 0:
        return "not_checked"
    if available == total:
        return "available"
    if available == 0:
        return "not_available"
    return "partial"
