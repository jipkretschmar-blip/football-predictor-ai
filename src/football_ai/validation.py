"""Small strict validators; nullable API metrics remain nullable, never coerced to zero."""
from datetime import datetime, timezone

VALID_COVERAGE = {"available", "empty", "not_available", "not_checked", "temporary_error", "invalid"}


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} moet een niet-lege tekst zijn")
    return value.strip()


def optional_nonnegative_int(value, field):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} moet een niet-negatief geheel getal of null zijn")
    return value


def normalize_utc(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("utc_date moet tekst zijn")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("wedstrijdtijd moet een timezone bevatten")
    return parsed.astimezone(timezone.utc).isoformat()


def coverage_status(value):
    if value not in VALID_COVERAGE:
        raise ValueError("Onbekende coverage-status")
    return value


def validate_match(record):
    match_id = required_text(record.get("id"), "id")
    home = record.get("home_team") or {}
    away = record.get("away_team") or {}
    home_id = required_text(home.get("id"), "home_team.id")
    away_id = required_text(away.get("id"), "away_team.id")
    if home_id == away_id:
        raise ValueError("Thuis- en uitclub mogen niet hetzelfde zijn")
    status = required_text(record.get("status"), "status")
    if status not in {"scheduled", "live", "finished", "postponed", "cancelled"}:
        raise ValueError("Onbekende wedstrijdstatus")
    score = record.get("score") or {}
    return {"id": match_id, "home_id": home_id, "away_id": away_id,
            "kickoff_utc": normalize_utc(record.get("utc_date")), "status": status,
            "home_score": optional_nonnegative_int(score.get("home"), "score.home"),
            "away_score": optional_nonnegative_int(score.get("away"), "score.away")}
