"""Idempotent import of OpenLigaDB fixtures, full-time scores and goal events."""
import json
from datetime import datetime, timezone

from src.football_ai.ingestion import record_coverage
from src.football_ai.providers.openligadb import OpenLigaDB


PROVIDER_CODE = "openligadb"
COMPETITION_CODE = "bl1"


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _year(value):
    try:
        year = int(value)
    except (ValueError, TypeError) as exc:
        raise ValueError("Kies een geldig Bundesliga-startjaar") from exc
    if not 1963 <= year <= datetime.now(timezone.utc).year:
        raise ValueError("Seizoen moet tussen 1963 en het huidige jaar liggen")
    return year


def import_openligadb_season(con, year, client=None, force=False):
    """Fetch one season (one request), then atomically upsert source-supported data."""
    year = _year(year)
    client = client or OpenLigaDB()
    scope = f"Bundesliga {year}/{year + 1}"
    recent = con.execute("SELECT finished_at FROM import_runs WHERE provider=? AND scope=? AND status='completed' ORDER BY finished_at DESC LIMIT 1",
                         (PROVIDER_CODE, scope)).fetchone()
    if recent and not force:
        try:
            last_run = datetime.fromisoformat(recent[0])
            if (datetime.now(timezone.utc) - last_run).total_seconds() < 6 * 60 * 60:
                return {"skipped": True, "reason": "Recent completed import is reused for six hours", "last_import": recent[0],
                        "fetched": 0, "inserted": 0, "updated": 0, "goal_events": 0, "players_observed": 0}
        except (TypeError, ValueError):
            pass
    started = _utc_now()
    cur = con.execute("INSERT INTO import_runs(provider,scope,status,started_at) VALUES(?,?,?,?)",
                      (PROVIDER_CODE, scope, "running", started))
    run_id = cur.lastrowid
    con.commit()
    fetched = inserted = updated = goal_count = player_count = 0
    try:
        rows = client.matches(year)
        fetched = len(rows)
        with con:
            provider_row = con.execute("INSERT INTO providers(code,name) VALUES(?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name RETURNING id",
                                       (PROVIDER_CODE, "OpenLigaDB (ODbL 1.0)")).fetchone()
            provider_id = provider_row[0]
            comp = con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name,country) VALUES(?,?,?,?) "
                               "ON CONFLICT(provider_id,provider_competition_id) DO UPDATE SET name=excluded.name,country=excluded.country RETURNING id",
                               (provider_id, COMPETITION_CODE, "Bundesliga", "Germany")).fetchone()[0]
            names = [str((r.get("leagueName") or "Bundesliga")).strip() for r in rows if isinstance(r, dict)]
            season_name = next((name.replace("1. Fußball-Bundesliga ", "") for name in names if name), f"{year}/{year + 1}")
            season = con.execute("INSERT INTO seasons(competition_id,provider_season_id,name,start_year,end_year,status) VALUES(?,?,?,?,?,?) "
                                 "ON CONFLICT(competition_id,provider_season_id) DO UPDATE SET name=excluded.name,start_year=excluded.start_year,end_year=excluded.end_year "
                                 "RETURNING id", (comp, str(year), season_name, year, year + 1, "available")).fetchone()[0]
            seen = set()
            observed_players = set()
            for row in rows:
                if not isinstance(row, dict) or row.get("matchID") is None:
                    raise ValueError("Wedstrijdrecord mist matchID")
                mid = str(row["matchID"])
                if mid in seen:
                    raise ValueError(f"Dubbele wedstrijd-ID in bronantwoord: {mid}")
                seen.add(mid)
                home, away = row.get("team1"), row.get("team2")
                if not isinstance(home, dict) or not isinstance(away, dict) or home.get("teamId") is None or away.get("teamId") is None:
                    raise ValueError(f"Wedstrijd {mid} mist club-ID's")
                club_ids = []
                team_names = []
                for team in (home, away):
                    team_id = str(team["teamId"])
                    name = str(team.get("teamName") or team_id)
                    con.execute("INSERT INTO clubs(provider_id,provider_team_id,name,country) VALUES(?,?,?,?) "
                                "ON CONFLICT(provider_id,provider_team_id) DO UPDATE SET name=excluded.name,country=excluded.country",
                                (provider_id, team_id, name, "Germany"))
                    club_ids.append(con.execute("SELECT id FROM clubs WHERE provider_id=? AND provider_team_id=?", (provider_id, team_id)).fetchone()[0])
                    team_names.append(name)
                if club_ids[0] == club_ids[1]:
                    raise ValueError(f"Wedstrijd {mid} heeft dezelfde club thuis en uit")
                results = row.get("matchResults")
                if results is not None and not isinstance(results, list):
                    raise ValueError(f"Wedstrijd {mid} heeft ongeldige matchResults")
                final = next((r for r in results or [] if isinstance(r, dict) and r.get("resultTypeKind") == "After90Minutes"), None)
                hs = final.get("pointsTeam1") if final else None
                aws = final.get("pointsTeam2") if final else None
                if (hs is None) != (aws is None):
                    raise ValueError(f"Wedstrijd {mid} heeft onvolledige eindscore")
                if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in (hs, aws) if v is not None):
                    raise ValueError(f"Wedstrijd {mid} heeft ongeldige eindscore")
                kickoff = row.get("matchDateTimeUTC") or row.get("matchDateTime")
                finished = bool(row.get("matchIsFinished"))
                status = "finished" if finished else "scheduled"
                result = None if hs is None else "H" if hs > aws else "D" if hs == aws else "A"
                existed = con.execute("SELECT 1 FROM matches WHERE provider_id=? AND provider_match_id=?", (provider_id, mid)).fetchone()
                con.execute("INSERT INTO matches(provider_id,provider_match_id,competition_id,season_id,kickoff_utc,status,home_club_id,away_club_id,home_name,away_name,home_score,away_score,result,source_updated_at) "
                            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(provider_id,provider_match_id) DO UPDATE SET "
                            "competition_id=excluded.competition_id,season_id=excluded.season_id,kickoff_utc=excluded.kickoff_utc,status=excluded.status,home_club_id=excluded.home_club_id,away_club_id=excluded.away_club_id,home_name=excluded.home_name,away_name=excluded.away_name,home_score=excluded.home_score,away_score=excluded.away_score,result=excluded.result,source_updated_at=excluded.source_updated_at",
                            (provider_id, mid, comp, season, kickoff, status, club_ids[0], club_ids[1], team_names[0], team_names[1], hs, aws, result, row.get("lastUpdateDateTime")))
                if existed: updated += 1
                else: inserted += 1
                match_db_id = con.execute("SELECT id FROM matches WHERE provider_id=? AND provider_match_id=?", (provider_id, mid)).fetchone()[0]
                record_coverage(con, "match", match_db_id, "lineups", "not_available", None, "OpenLigaDB response does not provide lineups")
                record_coverage(con, "match", match_db_id, "player_match_stats", "not_available", None, "Minutes and full player stats are not supplied")
                record_coverage(con, "match", match_db_id, "match_stats", "not_available", None, "Team match stats are not supplied")
                if "goals" not in row or not isinstance(row.get("goals"), list):
                    record_coverage(con, "match", match_db_id, "goals", "not_available", None, "Bron bevat geen geldige goals-lijst")
                    continue
                for goal in row["goals"]:
                    if not isinstance(goal, dict) or goal.get("goalID") is None:
                        raise ValueError(f"Wedstrijd {mid} bevat een ongeldige goal")
                    scorer_id = None
                    scorer = goal.get("goalGetterID")
                    scorer_name = goal.get("goalGetterName")
                    scoring_team = goal.get("scoringTeamId")
                    scorer_club = None
                    if scoring_team is not None:
                        scorer_club = con.execute("SELECT id FROM clubs WHERE provider_id=? AND provider_team_id=?", (provider_id, str(scoring_team))).fetchone()
                        scorer_club = scorer_club[0] if scorer_club else None
                    if scorer is not None and scorer_name:
                        con.execute("INSERT INTO players(provider_id,provider_player_id,name,current_club_id) VALUES(?,?,?,NULL) "
                                    "ON CONFLICT(provider_id,provider_player_id) DO UPDATE SET name=excluded.name",
                                    (provider_id, str(scorer), str(scorer_name)))
                        scorer_id = con.execute("SELECT id FROM players WHERE provider_id=? AND provider_player_id=?", (provider_id, str(scorer))).fetchone()[0]
                        if scorer_id is not None:
                            observed_players.add(scorer_id)
                        if scorer_club is not None:
                            con.execute("INSERT INTO season_squad_observations(season_id,club_id,player_id,first_observed_at,last_observed_at,observation_source) VALUES(?,?,?,?,?,?) "
                                        "ON CONFLICT(season_id,club_id,player_id) DO UPDATE SET last_observed_at=excluded.last_observed_at,observation_source=excluded.observation_source",
                                        (season, scorer_club, scorer_id, _utc_now(), _utc_now(), "OpenLigaDB goal event; geen volledige selectie"))
                    event = "own_goal" if goal.get("isOwnGoal") is True else "penalty_scored" if goal.get("isPenalty") is True else "goal"
                    con.execute("INSERT INTO goals_assists(match_id,provider_event_id,minute,scorer_id,event_type,detail,assist_status,club_id) VALUES(?,?,?,?,?,?,?,?) "
                                "ON CONFLICT(match_id,provider_event_id) DO UPDATE SET minute=excluded.minute,scorer_id=excluded.scorer_id,event_type=excluded.event_type,detail=excluded.detail,assist_id=NULL,assist_status='not_provided',club_id=excluded.club_id",
                                (match_db_id, str(goal["goalID"]), goal.get("matchMinute"), scorer_id, event, goal.get("comment"), "not_provided", scorer_club))
                    goal_count += 1
                record_coverage(con, "match", match_db_id, "goals", "available", len(row["goals"]), "OpenLigaDB goal events; assists are not supplied")
            player_count = len(observed_players)
            record_coverage(con, "season", season, "fixtures", "available" if rows else "empty", len(rows), "OpenLigaDB; completeness is not guaranteed by provider")
            record_coverage(con, "season", season, "players", "available" if player_count else "empty", player_count, "Only players observed in goal events; not a complete squad")
            record_coverage(con, "season", season, "lineups", "not_available", None, "Not supplied by OpenLigaDB")
            record_coverage(con, "season", season, "player_stats", "not_available", None, "Minutes and assists are not supplied by OpenLigaDB")
            record_coverage(con, "season", season, "match_stats", "not_available", None, "Not supplied by OpenLigaDB")
            con.execute("UPDATE import_runs SET status='completed',finished_at=?,fetched_count=?,inserted_count=?,updated_count=? WHERE id=?",
                        (_utc_now(), fetched, inserted, updated, run_id))
        return {"season_id": season, "fetched": fetched, "inserted": inserted, "updated": updated, "goal_events": goal_count, "players_observed": player_count}
    except Exception as exc:
        with con:
            con.execute("UPDATE import_runs SET status='failed',finished_at=?,fetched_count=?,inserted_count=?,updated_count=?,error_summary=? WHERE id=?",
                        (_utc_now(), fetched, inserted, updated, f"{type(exc).__name__}: {exc}"[:1000], run_id))
        raise
