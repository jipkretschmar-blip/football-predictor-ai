ALTER TABLE goals_assists ADD COLUMN club_id INTEGER REFERENCES clubs(id);
CREATE INDEX IF NOT EXISTS idx_goals_assists_club ON goals_assists(club_id, match_id);
