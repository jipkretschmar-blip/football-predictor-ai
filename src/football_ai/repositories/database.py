"""SQLite connection, schema migration and safe backup helpers."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = PROJECT_ROOT / "migrations"


def connect(path):
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path), timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def initialize_database(path):
    with connect(path) as con:
        con.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            version = migration.name.split("_", 1)[0]
            if con.execute("SELECT 1 FROM schema_migrations WHERE version=?", (version,)).fetchone():
                continue
            con.executescript(migration.read_text(encoding="utf-8"))
            con.execute("INSERT INTO schema_migrations VALUES (?, ?)", (version, datetime.now(timezone.utc).isoformat()))


def backup_database(path, destination):
    """Create a consistent SQLite backup using SQLite's online backup API."""
    source_path, destination_path = Path(path), Path(destination)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(source_path)) as source, sqlite3.connect(str(destination_path)) as target:
        source.backup(target)
    return destination_path
