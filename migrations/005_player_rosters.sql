ALTER TABLE players ADD COLUMN height_cm REAL;
ALTER TABLE player_season_stats ADD COLUMN yellow_cards INTEGER;
ALTER TABLE player_season_stats ADD COLUMN red_cards INTEGER;

CREATE TABLE IF NOT EXISTS season_squad_memberships (
  id INTEGER PRIMARY KEY,
  season_id INTEGER NOT NULL REFERENCES seasons(id) ON DELETE CASCADE,
  club_id INTEGER NOT NULL REFERENCES clubs(id),
  player_id INTEGER NOT NULL REFERENCES players(id),
  provider_id INTEGER NOT NULL REFERENCES providers(id),
  shirt_number INTEGER,
  source_updated_at TEXT NOT NULL,
  UNIQUE(season_id, club_id, player_id)
);
CREATE INDEX IF NOT EXISTS idx_squad_memberships_season_club
  ON season_squad_memberships(season_id, club_id, player_id);
