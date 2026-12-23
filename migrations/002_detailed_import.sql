PRAGMA foreign_keys = ON;
ALTER TABLE player_match_stats ADD COLUMN goals INTEGER;
ALTER TABLE player_match_stats ADD COLUMN assists INTEGER;
CREATE TABLE IF NOT EXISTS season_squad_observations (
  id INTEGER PRIMARY KEY,
  season_id INTEGER NOT NULL REFERENCES seasons(id) ON DELETE CASCADE,
  club_id INTEGER NOT NULL REFERENCES clubs(id),
  player_id INTEGER NOT NULL REFERENCES players(id),
  first_observed_at TEXT NOT NULL,
  last_observed_at TEXT NOT NULL,
  observation_source TEXT NOT NULL,
  UNIQUE(season_id, club_id, player_id)
);
CREATE TABLE IF NOT EXISTS timeline_events (
  id INTEGER PRIMARY KEY,
  match_id INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
  provider_event_id TEXT NOT NULL,
  sequence INTEGER,
  minute INTEGER,
  extra_minute INTEGER,
  period TEXT,
  event_type TEXT NOT NULL,
  club_id INTEGER REFERENCES clubs(id),
  player_id INTEGER REFERENCES players(id),
  var_decision TEXT,
  raw_json TEXT NOT NULL,
  UNIQUE(match_id, provider_event_id)
);
CREATE INDEX IF NOT EXISTS idx_timeline_events_match ON timeline_events(match_id, minute, sequence);
ALTER TABLE goals_assists ADD COLUMN assist_status TEXT NOT NULL DEFAULT 'not_provided';
