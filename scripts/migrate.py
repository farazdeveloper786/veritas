"""Applies migrations/*.sql in order. Safe to re-run. Usage: python scripts/migrate.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg  # noqa: E402

from veritas.config import settings  # noqa: E402


def main():
    if not settings.database_url:
        sys.exit("DATABASE_URL is not set. Copy .env.example to .env first.")
    files = sorted((Path(__file__).resolve().parents[1] / "migrations").glob("*.sql"))
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                     "(filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        done = {r[0] for r in conn.execute("SELECT filename FROM schema_migrations")}
        for f in files:
            if f.name in done:
                print("skip ", f.name)
                continue
            conn.execute(f.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (filename) VALUES (%s)", (f.name,))
            print("apply", f.name)
    print("Migrations finished.")


if __name__ == "__main__":
    main()
