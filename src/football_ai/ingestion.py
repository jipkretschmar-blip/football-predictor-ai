"""Idempotent persistence helpers for already fetched, validated provider records."""
import json
from datetime import datetime, timezone

from src.football_ai.validation import validate_match


def upsert_match(con, provider_id, competition_id, season_id, record):
    """Store a single fixture and its participating clubs; caller owns transaction."""
    match = validate_match(record)
    teams = (record["home_team"], record["away_team"])
    club_ids, names = [], []
    for team in teams:
        provider_team_id, name = str(team["id"]), str(team.get("name") or team["id"])
        con.execute("INSERT INTO clubs(provider_id,provider_team_id,name) VALUES(?,?,?) ON CONFLICT(provider_id,provider_team_id) DO UPDATE SET name=excluded.name", (provider_id, provider_team_id, name))
        club_ids.append(con.execute("SELECT id FROM clubs WHERE provider_id=? AND provider_team_id=?", (provider_id, provider_team_id)).fetchone()[0])
        names.append(name)
    score_home, score_away = match["home_score"], match["away_score"]
    result = None if score_home is None or score_away is None else "H" if score_home > score_away else "D" if score_home == score_away else "A"
    existed = con.execute("SELECT 1 FROM matches WHERE provider_id=? AND provider_match_id=?", (provider_id, match["id"])).fetchone() is not None
    con.execute("""INSERT INTO matches(provider_id,provider_match_id,competition_id,season_id,kickoff_utc,status,home_club_id,away_club_id,home_name,away_name,home_score,away_score,result)
      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(provider_id,provider_match_id) DO UPDATE SET kickoff_utc=excluded.kickoff_utc,status=excluded.status,home_club_id=excluded.home_club_id,away_club_id=excluded.away_club_id,home_name=excluded.home_name,away_name=excluded.away_name,home_score=excluded.home_score,away_score=excluded.away_score,result=excluded.result""",
      (provider_id, match["id"], competition_id, season_id, match["kickoff_utc"], match["status"], club_ids[0], club_ids[1], names[0], names[1], score_home, score_away, result))
    row = con.execute("SELECT id FROM matches WHERE provider_id=? AND provider_match_id=?", (provider_id, match["id"])).fetchone()
    return row[0], int(existed)


def record_coverage(con, scope_type, scope_id, data_type, status, item_count=None, details=None):
    now = datetime.now(timezone.utc).isoformat()
    con.execute("""INSERT INTO data_coverage(scope_type,scope_id,data_type,status,item_count,checked_at,details)
      VALUES(?,?,?,?,?,?,?) ON CONFLICT(scope_type,scope_id,data_type) DO UPDATE SET status=excluded.status,item_count=excluded.item_count,checked_at=excluded.checked_at,details=excluded.details""",
      (scope_type, str(scope_id), data_type, status, item_count, now, details))


def import_match_page(con, provider_id, competition_id, season_id, response):
    """Persist one documented matches response page; malformed rows are returned for audit."""
    payload = response.get("data") if isinstance(response, dict) else None
    if not isinstance(payload, list):
        raise ValueError("Wedstrijdrespons mist een data-lijst")
    inserted = updated = 0
    invalid = []
    for index, item in enumerate(payload):
        try:
            match_id, changed = upsert_match(con, provider_id, competition_id, season_id, item)
            if changed: updated += 1
            else: inserted += 1
        except (ValueError, KeyError, TypeError) as exc:
            raw = json.dumps(item, ensure_ascii=False, default=str)[:2000]
            invalid.append({"index": index, "error": str(exc), "record": raw})
            con.execute("INSERT INTO invalid_records(provider,record_type,provider_record_id,received_at,error,raw_json) VALUES(?,?,?,?,?,?)",
                        ("thestatsapi", "match", str(item.get("id", "")) if isinstance(item, dict) else None,
                         datetime.now(timezone.utc).isoformat(), str(exc), raw))
    record_coverage(con, "season", season_id, "fixtures", "available" if payload else "empty", len(payload))
    if invalid:
        record_coverage(con, "season", season_id, "invalid_fixtures", "invalid", len(invalid), f"{len(invalid)} ongeldige records")
    return {"fetched": len(payload), "inserted": inserted, "updated": updated, "invalid": invalid}


def _data_list(response, label):
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, list):
        raise ValueError(f"{label}-respons mist een data-lijst")
    return data


def _provider_id(value, field):
    if value is None or isinstance(value, (dict, list, bool)):
        raise ValueError(f"{field} ontbreekt of heeft een ongeldig formaat")
    return str(value)


def _club_id(con, provider_id, provider_team_id, name=None, country=None):
    provider_team_id = _provider_id(provider_team_id, "team_id")
    name = str(name or provider_team_id)
    con.execute("""INSERT INTO clubs(provider_id,provider_team_id,name,country) VALUES(?,?,?,?)
      ON CONFLICT(provider_id,provider_team_id) DO UPDATE SET name=excluded.name,country=COALESCE(excluded.country,clubs.country)""",
      (provider_id, provider_team_id, name, country))
    return con.execute("SELECT id FROM clubs WHERE provider_id=? AND provider_team_id=?", (provider_id, provider_team_id)).fetchone()[0]


def _player_id(con, provider_id, record, club_id=None):
    if not isinstance(record, dict):
        raise ValueError("Spelerrecord moet een object zijn")
    provider_player_id = _provider_id(record.get("id", record.get("player_id")), "player_id")
    name = str(record.get("name") or record.get("player_name") or provider_player_id)
    con.execute("""INSERT INTO players(provider_id,provider_player_id,name,position,date_of_birth,nationality,current_club_id,height_cm)
      VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(provider_id,provider_player_id) DO UPDATE SET
      name=excluded.name,position=COALESCE(excluded.position,players.position),
      date_of_birth=COALESCE(excluded.date_of_birth,players.date_of_birth),
      nationality=COALESCE(excluded.nationality,players.nationality),
      current_club_id=COALESCE(excluded.current_club_id,players.current_club_id),
      height_cm=COALESCE(excluded.height_cm,players.height_cm)""",
      (provider_id, provider_player_id, name, record.get("position"), record.get("date_of_birth"), record.get("nationality"), club_id, record.get("height_cm")))
    return con.execute("SELECT id FROM players WHERE provider_id=? AND provider_player_id=?", (provider_id, provider_player_id)).fetchone()[0]


def import_clubs(con, provider_id, response):
    rows = _data_list(response, "Clubs")
    count = 0
    for row in rows:
        _club_id(con, provider_id, row.get("id"), row.get("name"), row.get("country"))
        count += 1
    record_coverage(con, "provider", provider_id, "clubs", "available" if count else "empty", count)
    return {"fetched": len(rows), "stored": count}


def import_players(con, provider_id, response):
    rows = _data_list(response, "Spelers")
    count = 0
    for row in rows:
        club_id = None
        team = row.get("current_team")
        if isinstance(team, dict) and team.get("id") is not None:
            club_id = _club_id(con, provider_id, team["id"], team.get("name"))
        _player_id(con, provider_id, row, club_id)
        count += 1
    record_coverage(con, "provider", provider_id, "players", "available" if count else "empty", count)
    return {"fetched": len(rows), "stored": count}


def _observe_season_player(con, season_id, club_id, player_id, source):
    now = datetime.now(timezone.utc).isoformat()
    con.execute("""INSERT INTO season_squad_observations(season_id,club_id,player_id,first_observed_at,last_observed_at,observation_source)
      VALUES(?,?,?,?,?,?) ON CONFLICT(season_id,club_id,player_id) DO UPDATE SET
      last_observed_at=excluded.last_observed_at,observation_source=excluded.observation_source""",
      (season_id, club_id, player_id, now, now, source))


def import_season_squad(con, provider_id, season_id, club_id, response, source="documented_match_observation"):
    """Store observed season membership; this is not a claim of a complete historical roster."""
    rows = _data_list(response, "Seizoensspelers")
    stored = 0
    for row in rows:
        pid = _player_id(con, provider_id, row, club_id)
        _observe_season_player(con, season_id, club_id, pid, source)
        stored += 1
    record_coverage(con, "season", season_id, "squad_observations", "available" if stored else "empty", stored,
                    "Geobserveerde spelers; geen volledige seizoensselectiegarantie")
    return {"fetched": len(rows), "stored": stored, "complete_roster": False}


def import_season_squad_memberships(con, provider_id, season_id, club_id, response, source="provider_squad"):
    """Store provider-returned roster rows separately from goal/lineup observations.

    This function records the exact response rows and does not infer a complete
    roster from goals or match lineups. Callers must only use it for an endpoint
    documented as a squad/roster response.
    """
    rows = _data_list(response, "Clubselectie")
    now = datetime.now(timezone.utc).isoformat()
    stored = 0
    for row in rows:
        if not isinstance(row, dict) or not str(row.get("name") or "").strip():
            raise ValueError("Elk selectie-record moet een echte naam bevatten")
        if row.get("id", row.get("player_id")) is None:
            raise ValueError("Elk selectie-record moet een provider player ID bevatten")
        club_info = row.get("current_team") if isinstance(row.get("current_team"), dict) else {}
        player_id = _player_id(con, provider_id, row, club_id)
        jersey = row.get("jersey_number", club_info.get("jersey_number"))
        if jersey is not None and (isinstance(jersey, bool) or not isinstance(jersey, int) or jersey < 0):
            raise ValueError("jersey_number moet een niet-negatief geheel getal of null zijn")
        height = row.get("height_cm")
        if height is not None and (isinstance(height, bool) or not isinstance(height, (int, float)) or not 100 <= height <= 250):
            raise ValueError("height_cm moet een geldige lengte in centimeters of null zijn")
        con.execute("UPDATE players SET height_cm=COALESCE(?,height_cm) WHERE id=?", (height, player_id))
        con.execute("""INSERT INTO season_squad_memberships(season_id,club_id,player_id,provider_id,shirt_number,source_updated_at)
          VALUES(?,?,?,?,?,?) ON CONFLICT(season_id,club_id,player_id) DO UPDATE SET provider_id=excluded.provider_id,
          shirt_number=excluded.shirt_number,source_updated_at=excluded.source_updated_at""",
          (season_id, club_id, player_id, provider_id, jersey, now))
        stored += 1
    record_coverage(con, "club_season", f"{club_id}:{season_id}", "squad", "available" if stored else "empty",
                    stored, f"Provider roster response via {source}; opgeslagen rijen {stored}; geen ontbrekende rijen afgeleid")
    # A non-empty response is not proof that the provider returned every player.
    return {"fetched": len(rows), "stored": stored, "complete_roster": False, "source": source}


def import_lineups(con, provider_id, match_id, response):
    match = con.execute("SELECT season_id,home_club_id,away_club_id FROM matches WHERE id=?", (match_id,)).fetchone()
    if not match:
        raise ValueError("Wedstrijd moet vóór de opstelling bestaan")
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, dict) or not any(k in data for k in ("home", "away")):
        raise ValueError("Opstellingsrespons moet home/away bevatten")
    total = 0
    for side, club_id in (("home", match["home_club_id"]), ("away", match["away_club_id"])):
        section = data.get(side)
        if not isinstance(section, dict):
            continue
        for key, role in (("starting_xi", "starter"), ("substitutes", "substitute")):
            players = section.get(key) or []
            if not isinstance(players, list):
                raise ValueError(f"lineups.{side}.{key} moet een lijst zijn")
            for item in players:
                pid = _player_id(con, provider_id, item, club_id)
                con.execute("""INSERT INTO lineups(match_id,club_id,player_id,role,position,shirt_number) VALUES(?,?,?,?,?,?)
                  ON CONFLICT(match_id,player_id) DO UPDATE SET club_id=excluded.club_id,role=excluded.role,
                  position=excluded.position,shirt_number=excluded.shirt_number""",
                  (match_id, club_id, pid, role, item.get("position"), item.get("number")))
                _observe_season_player(con, match["season_id"], club_id, pid, "lineup")
                total += 1
    record_coverage(con, "match", match_id, "lineups", "available" if total else "empty", total)
    return {"stored": total}


def record_match_data_error(con, scope_type, scope_id, data_type, category, message):
    status = category if category in {"not_available", "temporary_error", "invalid"} else "invalid"
    record_coverage(con, scope_type, scope_id, data_type, status, None, str(message)[:1000])


def _upsert_player_match(con, provider_id, match_id, season_id, row):
    team_id = row.get("team_id")
    club_id = None
    if team_id is not None:
        club_id = con.execute("SELECT id FROM clubs WHERE provider_id=? AND provider_team_id=?", (provider_id, str(team_id))).fetchone()
        if club_id is None:
            club_id = _club_id(con, provider_id, team_id, str(team_id))
        club_id = club_id[0]
    player_info = {"id": row.get("player_id"), "name": row.get("player_name"), "position": row.get("position")}
    pid = _player_id(con, provider_id, player_info, club_id)
    _observe_season_player(con, season_id, club_id, pid, "match_player_stats") if club_id is not None else None
    return pid, club_id


def import_match_player_stats(con, provider_id, match_id, response):
    match = con.execute("SELECT season_id FROM matches WHERE id=?", (match_id,)).fetchone()
    if not match:
        raise ValueError("Wedstrijd moet vóór spelersstatistieken bestaan")
    rows = _data_list(response, "Spelersstatistieken per wedstrijd")
    meta = response.get("meta") or {}
    provider_status = meta.get("detailed_stats")
    availability = "available" if provider_status == "available" else "not_available" if provider_status == "unavailable" else "not_checked"
    for row in rows:
        pid, club_id = _upsert_player_match(con, provider_id, match_id, match["season_id"], row)
        minutes = row.get("minutes_played")
        if minutes is not None and (isinstance(minutes, bool) or not isinstance(minutes, int) or minutes < 0):
            raise ValueError("minutes_played moet niet-negatief geheel getal of null zijn")
        goals = (row.get("shooting") or {}).get("goals")
        assists = (row.get("passing") or {}).get("assists")
        raw = json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str)
        con.execute("""INSERT INTO player_match_stats(match_id,player_id,club_id,minutes_played,rating,stats_json,availability,goals,assists)
          VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(match_id,player_id) DO UPDATE SET club_id=excluded.club_id,
          minutes_played=excluded.minutes_played,rating=excluded.rating,stats_json=excluded.stats_json,
          availability=excluded.availability,goals=excluded.goals,assists=excluded.assists""",
          (match_id, pid, club_id, minutes, row.get("rating"), raw, availability, goals, assists))
    details = f"provider.detailed_stats={provider_status}; nullwaarden blijven null" if provider_status else "Geen detailstatus meegestuurd"
    record_coverage(con, "match", match_id, "player_match_stats", "available" if rows and availability == "available" else availability, len(rows), details)
    return {"stored": len(rows), "provider_status": provider_status}


def import_player_season_stats(con, provider_id, season_id, response, expected_player_id=None):
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, dict):
        raise ValueError("Seizoensstatistieken moeten één data-object bevatten")
    if expected_player_id is not None and str(data.get("player_id")) != str(expected_player_id):
        raise ValueError("Player ID in antwoord komt niet overeen met opgevraagde speler")
    player_id = _player_id(con, provider_id, {"id": data.get("player_id"), "name": data.get("player_name")})
    club_id = None
    if data.get("team_id") is not None:
        existing_club = con.execute("SELECT id FROM clubs WHERE provider_id=? AND provider_team_id=?",
                                    (provider_id, str(data["team_id"]))).fetchone()
        club_id = existing_club[0] if existing_club else _club_id(con, provider_id, data["team_id"])
    scoring = data.get("scoring") or {}
    discipline = data.get("discipline") or {}
    fields = (data.get("appearances"), data.get("starts"), data.get("minutes_played"), scoring.get("goals"), scoring.get("assists"),
              discipline.get("yellow_cards"), discipline.get("red_cards"))
    stats_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)
    con.execute("""INSERT INTO player_season_stats(season_id,player_id,club_id,appearances,starts,minutes_played,goals,assists,yellow_cards,red_cards,stats_json,availability)
      VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(season_id,player_id) DO UPDATE SET club_id=excluded.club_id,
      appearances=excluded.appearances,starts=excluded.starts,minutes_played=excluded.minutes_played,
      goals=excluded.goals,assists=excluded.assists,yellow_cards=excluded.yellow_cards,red_cards=excluded.red_cards,
      stats_json=excluded.stats_json,availability='available'""",
      (season_id, player_id, club_id, *fields, stats_json, "available"))
    _observe_season_player(con, season_id, club_id, player_id, "player_season_stats") if club_id is not None else None
    record_coverage(con, "player", player_id, f"season_stats:{season_id}", "available", 1)
    return {"stored": 1}


def import_match_stats(con, provider_id, match_id, response):
    match = con.execute("SELECT home_club_id,away_club_id FROM matches WHERE id=?", (match_id,)).fetchone()
    if not match:
        raise ValueError("Wedstrijd moet vóór wedstrijdstatistieken bestaan")
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, dict):
        raise ValueError("Wedstrijdstatistieken moeten een data-object bevatten")
    meta = response.get("meta") or {}
    status = meta.get("detailed_stats")
    availability = "available" if status == "available" else "not_available" if status == "unavailable" else "not_checked"
    count = 0
    for category, periods in data.items():
        if not isinstance(periods, dict):
            continue
        for period, values in periods.items():
            if not isinstance(values, dict) or not {"home", "away"}.issubset(values):
                continue
            for side, club_id in (("home", match["home_club_id"]), ("away", match["away_club_id"])):
                value = values.get(side)
                if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                    raise ValueError(f"Ongeldige wedstrijdstatistiek: {category}.{period}.{side}")
                stat_type = f"{category}.{period}"
                con.execute("""INSERT INTO match_stats(match_id,club_id,stat_type,value,availability) VALUES(?,?,?,?,?)
                  ON CONFLICT(match_id,club_id,stat_type) DO UPDATE SET value=excluded.value,availability=excluded.availability""",
                  (match_id, club_id, stat_type, value, availability))
                count += 1
    record_coverage(con, "match", match_id, "match_stats", "available" if count and availability == "available" else availability, count,
                    f"provider.detailed_stats={status}; nullwaarden blijven null")
    return {"stored": count, "provider_status": status}


def import_timeline(con, provider_id, match_id, response):
    data = response.get("data") if isinstance(response, dict) else None
    events = data.get("events") if isinstance(data, dict) else None
    if not isinstance(events, list):
        raise ValueError("Timeline mist data.events-lijst")
    coverage = (response.get("meta") or {}).get("coverage")
    if coverage == "none":
        record_coverage(con, "match", match_id, "timeline", "not_available", 0, "Provider meldt coverage=none")
        return {"stored": 0, "coverage": coverage}
    count = 0
    for index, event in enumerate(events):
        if not isinstance(event, dict) or not event.get("type"):
            raise ValueError("Ongeldig timeline-event")
        sequence = event.get("sequence")
        provider_event_id = str(sequence) if sequence is not None else f"index:{index}"
        team, player = event.get("team") or {}, event.get("player") or {}
        club_id = None
        if team.get("id") is not None:
            club_id = _club_id(con, provider_id, team["id"], team.get("name"))
        player_id = _player_id(con, provider_id, player, club_id) if player.get("id") is not None else None
        raw = json.dumps(event, ensure_ascii=False, separators=(",", ":"), default=str)
        con.execute("""INSERT INTO timeline_events(match_id,provider_event_id,sequence,minute,extra_minute,period,event_type,club_id,player_id,var_decision,raw_json)
          VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(match_id,provider_event_id) DO UPDATE SET sequence=excluded.sequence,
          minute=excluded.minute,extra_minute=excluded.extra_minute,period=excluded.period,event_type=excluded.event_type,
          club_id=excluded.club_id,player_id=excluded.player_id,var_decision=excluded.var_decision,raw_json=excluded.raw_json""",
          (match_id, provider_event_id, sequence, event.get("minute"), event.get("extra_time"), event.get("period"),
           str(event["type"]), club_id, player_id, event.get("var_decision"), raw))
        event_type = str(event["type"])
        if event_type in {"goal", "penalty_scored", "own_goal"}:
            con.execute("""INSERT INTO goals_assists(match_id,provider_event_id,minute,extra_minute,scorer_id,assist_id,event_type,detail,assist_status)
              VALUES(?,?,?,?,?,NULL,?,?,?) ON CONFLICT(match_id,provider_event_id) DO UPDATE SET minute=excluded.minute,
              extra_minute=excluded.extra_minute,scorer_id=excluded.scorer_id,event_type=excluded.event_type,
              detail=excluded.detail,assist_id=NULL,assist_status='not_provided'""",
              (match_id, provider_event_id, event.get("minute"), event.get("extra_time"), player_id, event_type,
               event.get("detail"), "not_provided"))
        count += 1
    record_coverage(con, "match", match_id, "timeline", "available" if count else "empty", count,
                    f"provider.coverage={coverage or 'unspecified'}; events opgeslagen zonder afgeleide assist/wisselspelers")
    return {"stored": count, "coverage": coverage}


def _import_timeline_type(con, provider_id, match_id, response, event_types, data_type):
    data = response.get("data") if isinstance(response, dict) else None
    events = data.get("events") if isinstance(data, dict) else None
    if not isinstance(events, list):
        raise ValueError("Timeline mist data.events-lijst")
    filtered = {"meta": response.get("meta", {}), "data": {"events": [e for e in events if isinstance(e, dict) and e.get("type") in event_types]}}
    result = import_timeline(con, provider_id, match_id, filtered)
    record_coverage(con, "match", match_id, data_type,
                    "not_available" if result.get("coverage") == "none" else "available" if result["stored"] else "empty",
                    result["stored"], "Uit de officiële timeline gefilterd; eventkoppelingen niet afgeleid")
    return result


def import_goals_assists(con, provider_id, match_id, response):
    """Import timeline goal events; assist totals remain in player statistics because event links are undocumented."""
    return _import_timeline_type(con, provider_id, match_id, response,
                                 {"goal", "penalty_scored", "own_goal"}, "goals_assists")


def import_substitutions(con, provider_id, match_id, response):
    """Import documented substitution events as generic timeline entries, without inferring player on/off."""
    return _import_timeline_type(con, provider_id, match_id, response, {"substitution"}, "substitutions")
