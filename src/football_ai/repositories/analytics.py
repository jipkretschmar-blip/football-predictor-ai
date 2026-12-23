"""Read-only, parameterized SQLite queries shared by Football AI screens."""

import pandas as pd


def _frame(con, sql, params=()):
    return pd.read_sql_query(sql, con, params=params)


def dashboard_summary(con):
    row = con.execute("""SELECT
      (SELECT COUNT(*) FROM competitions), (SELECT COUNT(*) FROM seasons),
      (SELECT COUNT(*) FROM clubs), (SELECT COUNT(*) FROM players),
      (SELECT COUNT(*) FROM matches), (SELECT COUNT(*) FROM match_stats),
      (SELECT COUNT(*) FROM player_match_stats), (SELECT MAX(checked_at) FROM data_coverage),
      (SELECT MAX(finished_at) FROM import_runs)""").fetchone()
    return {"competitions": row[0], "seasons": row[1], "clubs": row[2], "players": row[3],
            "matches": row[4], "match_stats": row[5], "player_match_stats": row[6],
            "last_checked": row[7], "last_import": row[8]}


def seasons(con):
    return _frame(con, """SELECT s.id,s.name,s.start_year,s.end_year,s.status,c.name AS competition,
      COUNT(DISTINCT m.id) AS matches,
      SUM(CASE WHEN m.status='finished' THEN 1 ELSE 0 END) AS finished_matches
      FROM seasons s JOIN competitions c ON c.id=s.competition_id LEFT JOIN matches m ON m.season_id=s.id
      GROUP BY s.id ORDER BY s.start_year DESC,s.name DESC""")


def match_list(con, season_id=None, club_id=None, status=None, search=None, date_from=None, date_to=None):
    clauses, params = [], []
    if season_id is not None:
        clauses.append("m.season_id=?"); params.append(int(season_id))
    if club_id is not None:
        clauses.append("(m.home_club_id=? OR m.away_club_id=?)"); params.extend((int(club_id), int(club_id)))
    if status:
        clauses.append("m.status=?"); params.append(status)
    if search:
        clauses.append("(m.home_name LIKE ? OR m.away_name LIKE ? OR s.name LIKE ?)")
        term=f"%{search.strip()}%"; params.extend((term,term,term))
    if date_from:
        clauses.append("substr(m.kickoff_utc,1,10)>=?"); params.append(str(date_from))
    if date_to:
        clauses.append("substr(m.kickoff_utc,1,10)<=?"); params.append(str(date_to))
    where=" WHERE "+" AND ".join(clauses) if clauses else ""
    return _frame(con, """SELECT m.id,m.kickoff_utc,m.status,m.home_name,m.away_name,m.home_score,m.away_score,
      s.name AS season,c.name AS competition FROM matches m JOIN seasons s ON s.id=m.season_id
      JOIN competitions c ON c.id=s.competition_id"""+where+" ORDER BY m.kickoff_utc DESC,m.id DESC", params)


def club_list(con, search=None):
    term=f"%{search.strip()}%" if search and search.strip() else None
    return _frame(con, """SELECT c.id,c.name,c.country,
      COUNT(DISTINCT m.id) AS matches,
      SUM(CASE WHEN m.status='finished' AND m.home_club_id=c.id THEN COALESCE(m.home_score,0)
               WHEN m.status='finished' AND m.away_club_id=c.id THEN COALESCE(m.away_score,0) ELSE 0 END) AS goals_for,
      SUM(CASE WHEN m.status='finished' AND m.home_club_id=c.id THEN COALESCE(m.away_score,0)
               WHEN m.status='finished' AND m.away_club_id=c.id THEN COALESCE(m.home_score,0) ELSE 0 END) AS goals_against
      FROM clubs c LEFT JOIN matches m ON m.home_club_id=c.id OR m.away_club_id=c.id
      WHERE (? IS NULL OR c.name LIKE ?) GROUP BY c.id ORDER BY c.name""", (term,term))


def player_list(con, search=None, club_id=None):
    term=f"%{search.strip()}%" if search and search.strip() else None
    return _frame(con, """SELECT p.id,p.name,p.position,COALESCE(c.name,
      (SELECT c2.name FROM season_squad_observations o2 JOIN clubs c2 ON c2.id=o2.club_id
       WHERE o2.player_id=p.id ORDER BY o2.last_observed_at DESC LIMIT 1)) AS club,p.current_club_id,
      CASE WHEN COUNT(DISTINCT pms.match_id)=0 THEN NULL ELSE COUNT(DISTINCT pms.match_id) END AS appearances,
      SUM(pms.minutes_played) AS minutes,
      COALESCE(SUM(pms.goals),(SELECT CASE WHEN COUNT(*)=0 THEN NULL ELSE SUM(CASE WHEN ga.event_type='own_goal' THEN 0 ELSE 1 END) END
       FROM goals_assists ga WHERE ga.scorer_id=p.id)) AS goals,
      SUM(pms.assists) AS assists
      FROM players p LEFT JOIN clubs c ON c.id=p.current_club_id
      LEFT JOIN player_match_stats pms ON pms.player_id=p.id
      WHERE (? IS NULL OR p.name LIKE ?) AND (? IS NULL OR p.current_club_id=?)
      GROUP BY p.id ORDER BY p.name""", (term,term,club_id,club_id))


def club_detail(con, club_id, season_id=None):
    args=[int(club_id)]
    extra=""
    if season_id is not None:
        extra=" AND m.season_id=?"; args.append(int(season_id))
    history=_frame(con,"""SELECT m.kickoff_utc,m.status,m.home_name,m.away_name,m.home_score,m.away_score,s.name AS season
      FROM matches m JOIN seasons s ON s.id=m.season_id WHERE (m.home_club_id=? OR m.away_club_id=?)
      """+extra+" ORDER BY m.kickoff_utc DESC",[int(club_id),int(club_id)]+([int(season_id)] if season_id is not None else []))
    squad=_frame(con,"""SELECT DISTINCT p.id,p.name,p.position,p.current_club_id,
      MAX(o.last_observed_at) AS last_observed_at FROM players p
      LEFT JOIN season_squad_observations o ON o.player_id=p.id AND o.club_id=?
      WHERE p.current_club_id=? OR o.id IS NOT NULL GROUP BY p.id ORDER BY p.name""",(int(club_id),int(club_id)))
    return history,squad


def player_detail(con, player_id, season_id=None):
    profile=_frame(con,"""SELECT p.id,p.name,p.position,p.date_of_birth,p.nationality,c.name AS club
      FROM players p LEFT JOIN clubs c ON c.id=p.current_club_id WHERE p.id=?""",(int(player_id),))
    args=[int(player_id)]; extra=""
    if season_id is not None:
        extra=" AND m.season_id=?"; args.append(int(season_id))
    match_rows=_frame(con,"""SELECT m.kickoff_utc,m.home_name,m.away_name,m.home_score,m.away_score,
      pms.minutes_played,pms.rating,pms.goals,pms.assists,pms.availability,s.name AS season
      FROM player_match_stats pms JOIN matches m ON m.id=pms.match_id JOIN seasons s ON s.id=m.season_id
      WHERE pms.player_id=?"""+extra+" ORDER BY m.kickoff_utc DESC",args)
    season_rows=_frame(con,"""SELECT s.name AS season,ps.appearances,ps.starts,ps.minutes_played,ps.goals,ps.assists,ps.availability
      FROM player_season_stats ps JOIN seasons s ON s.id=ps.season_id WHERE ps.player_id=?
      AND (? IS NULL OR ps.season_id=?) ORDER BY s.start_year DESC""",(int(player_id),season_id,season_id))
    return profile,match_rows,season_rows


def match_detail(con, match_id):
    match=_frame(con,"""SELECT m.*,s.name AS season,c.name AS competition FROM matches m
      JOIN seasons s ON s.id=m.season_id JOIN competitions c ON c.id=s.competition_id WHERE m.id=?""",(int(match_id),))
    lineups=_frame(con,"""SELECT l.club_id,c.name AS club,p.id AS player_id,p.name AS player,l.role,l.position,l.shirt_number
      FROM lineups l JOIN clubs c ON c.id=l.club_id JOIN players p ON p.id=l.player_id WHERE l.match_id=?
      ORDER BY l.club_id,CASE l.role WHEN 'starter' THEN 0 ELSE 1 END,p.name""",(int(match_id),))
    pstats=_frame(con,"""SELECT p.name AS player,c.name AS club,pms.minutes_played,pms.rating,pms.goals,pms.assists,pms.availability
      FROM player_match_stats pms JOIN players p ON p.id=pms.player_id LEFT JOIN clubs c ON c.id=pms.club_id
      WHERE pms.match_id=? ORDER BY c.name,p.name""",(int(match_id),))
    stats=_frame(con,"""SELECT c.name AS club,ms.stat_type,ms.value,ms.availability FROM match_stats ms
      JOIN clubs c ON c.id=ms.club_id WHERE ms.match_id=? ORDER BY ms.stat_type,c.name""",(int(match_id),))
    goals=_frame(con,"""SELECT ga.minute,ga.extra_minute,ga.event_type,ga.detail,c.name AS club,p.name AS scorer,a.name AS assist,
      ga.assist_status FROM goals_assists ga LEFT JOIN players p ON p.id=ga.scorer_id
      LEFT JOIN players a ON a.id=ga.assist_id LEFT JOIN clubs c ON c.id=ga.club_id
      WHERE ga.match_id=? ORDER BY ga.minute,ga.extra_minute""",(int(match_id),))
    timeline=_frame(con,"""SELECT te.minute,te.extra_minute,te.period,te.event_type,c.name AS club,p.name AS player,te.var_decision
      FROM timeline_events te LEFT JOIN clubs c ON c.id=te.club_id LEFT JOIN players p ON p.id=te.player_id
      WHERE te.match_id=? ORDER BY te.minute,te.sequence""",(int(match_id),))
    changes=_frame(con,"""SELECT s.minute,s.extra_minute,c.name AS club,onp.name AS player_in,offp.name AS player_out
      FROM substitutions s LEFT JOIN clubs c ON c.id=s.club_id LEFT JOIN players onp ON onp.id=s.player_on_id
      LEFT JOIN players offp ON offp.id=s.player_off_id WHERE s.match_id=? ORDER BY s.minute,s.extra_minute""",(int(match_id),))
    coverage=_frame(con,"SELECT data_type,status,item_count,checked_at,details FROM data_coverage WHERE scope_type='match' AND scope_id=? ORDER BY data_type",(str(match_id),))
    return match,lineups,pstats,stats,goals,timeline,changes,coverage


def analytics_overview(con, season_id=None, club_id=None):
    args=[]; where=[]
    if season_id is not None: where.append("m.season_id=?"); args.append(int(season_id))
    if club_id is not None: where.append("(m.home_club_id=? OR m.away_club_id=?)"); args.extend((int(club_id),int(club_id)))
    filt=" WHERE "+" AND ".join(where) if where else ""
    goals=_frame(con,"""SELECT c.name AS club,SUM(CASE WHEN m.home_club_id=c.id THEN m.home_score ELSE m.away_score END) AS goals
      FROM matches m JOIN clubs c ON c.id=m.home_club_id OR c.id=m.away_club_id
      WHERE m.status='finished' AND m.home_score IS NOT NULL AND m.away_score IS NOT NULL"""+
      ((" AND m.season_id=?" if season_id is not None else "")+(" AND c.id=?" if club_id is not None else ""))+
      " GROUP BY c.id ORDER BY goals DESC",([int(season_id)] if season_id is not None else [])+([int(club_id)] if club_id is not None else []))
    join_extra=" AND (m.home_club_id=? OR m.away_club_id=?)" if club_id is not None else ""
    season_filter=" WHERE s.id=?" if season_id is not None else ""
    season_params=([int(club_id),int(club_id)] if club_id is not None else [])+([int(season_id)] if season_id is not None else [])
    byseason=_frame(con,"""SELECT s.name AS season,COUNT(m.id) AS matches,SUM(CASE WHEN m.status='finished' THEN 1 ELSE 0 END) AS finished,
      SUM(CASE WHEN m.home_score IS NOT NULL AND m.away_score IS NOT NULL THEN m.home_score+m.away_score END) AS goals
      FROM seasons s LEFT JOIN matches m ON m.season_id=s.id"""+join_extra+season_filter+" GROUP BY s.id ORDER BY s.start_year",season_params)
    outcomes=_frame(con,"""SELECT SUM(CASE WHEN result='H' THEN 1 ELSE 0 END) AS home_wins,
      SUM(CASE WHEN result='D' THEN 1 ELSE 0 END) AS draws,SUM(CASE WHEN result='A' THEN 1 ELSE 0 END) AS away_wins
      FROM matches m"""+filt,args)
    scorers=_frame(con,"""WITH provider_stats AS (
        SELECT pms.player_id,SUM(pms.goals) AS goals,SUM(pms.assists) AS assists,SUM(pms.minutes_played) AS minutes,
          MAX(pms.club_id) AS club_id FROM player_match_stats pms JOIN matches m ON m.id=pms.match_id
        WHERE (? IS NULL OR m.season_id=?) AND (? IS NULL OR pms.club_id=?) GROUP BY pms.player_id
      ), event_stats AS (
        SELECT ga.scorer_id AS player_id,SUM(CASE WHEN ga.event_type='own_goal' THEN 0 ELSE 1 END) AS goals,
          NULL AS assists,NULL AS minutes,
          CASE WHEN COUNT(DISTINCT ga.club_id)=1 THEN MIN(ga.club_id) ELSE NULL END AS club_id
        FROM goals_assists ga JOIN matches m ON m.id=ga.match_id
        WHERE ga.scorer_id IS NOT NULL AND (? IS NULL OR m.season_id=?) AND (? IS NULL OR ga.club_id=?)
        GROUP BY ga.scorer_id
      ) SELECT p.name AS player,c.name AS club,COALESCE(ps.goals,es.goals) AS goals,ps.assists,ps.minutes
        FROM players p LEFT JOIN provider_stats ps ON ps.player_id=p.id LEFT JOIN event_stats es ON es.player_id=p.id
        LEFT JOIN clubs c ON c.id=COALESCE(ps.club_id,es.club_id)
        WHERE ps.player_id IS NOT NULL OR es.player_id IS NOT NULL
        ORDER BY goals DESC,p.name LIMIT 20""",
        (season_id,season_id,club_id,club_id,season_id,season_id,club_id,club_id))
    return goals,byseason,outcomes,scorers


def data_center(con):
    per_season=_frame(con,"""SELECT s.id,s.name,s.status,COUNT(DISTINCT m.id) AS matches,
      COUNT(DISTINCT CASE WHEN l.id IS NOT NULL THEN l.match_id END) AS matches_with_lineups,
      COUNT(DISTINCT pms.match_id) AS matches_with_player_stats,
      COUNT(DISTINCT ms.match_id) AS matches_with_match_stats
      FROM seasons s LEFT JOIN matches m ON m.season_id=s.id LEFT JOIN lineups l ON l.match_id=m.id
      LEFT JOIN player_match_stats pms ON pms.match_id=m.id LEFT JOIN match_stats ms ON ms.match_id=m.id
      GROUP BY s.id ORDER BY s.start_year DESC""")
    coverage=_frame(con,"SELECT scope_type,scope_id,data_type,status,item_count,checked_at,details FROM data_coverage ORDER BY checked_at DESC LIMIT 500")
    runs=_frame(con,"SELECT provider,scope,status,started_at,finished_at,fetched_count,inserted_count,updated_count,error_summary FROM import_runs ORDER BY started_at DESC LIMIT 100")
    invalid=_frame(con,"SELECT provider,record_type,provider_record_id,received_at,error FROM invalid_records ORDER BY received_at DESC LIMIT 100")
    return per_season,coverage,runs,invalid
