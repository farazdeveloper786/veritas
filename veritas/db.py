"""PostgreSQL access. Every query is parameterized (no string formatting of user data)."""
import json
from datetime import datetime, timedelta, timezone

from .config import settings


def utcnow():
    return datetime.now(timezone.utc)


class PgStore:
    """Thin repository over psycopg 3. One short-lived connection per call."""

    def _conn(self):
        import psycopg
        from psycopg.rows import dict_row
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env.")
        return psycopg.connect(settings.database_url, row_factory=dict_row)

    def _run(self, sql, params=(), fetch=None):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            if fetch == "one":
                return cur.fetchone()
            if fetch == "all":
                return cur.fetchall()
            return None

    # ----- users -----
    def get_user_by_email(self, email):
        return self._run("SELECT id, email, password_hash FROM users WHERE email = %s",
                         (email,), "one")

    def create_user(self, email, password_hash):
        """Returns new id, or None if the email already exists."""
        row = self._run(
            "INSERT INTO users (email, password_hash) VALUES (%s, %s) "
            "ON CONFLICT (email) DO NOTHING RETURNING id", (email, password_hash), "one")
        return row["id"] if row else None

    def touch_login(self, user_id):
        self._run("UPDATE users SET last_login_at = now() WHERE id = %s", (user_id,))

    # ----- verification codes -----
    def invalidate_pending(self, email):
        self._run("UPDATE verification_codes SET used_at = now() "
                  "WHERE email = %s AND used_at IS NULL", (email,))

    def create_pending(self, email, code_hash, password_hash, expires_at):
        self._run("INSERT INTO verification_codes (email, code_hash, password_hash, expires_at) "
                  "VALUES (%s, %s, %s, %s)", (email, code_hash, password_hash, expires_at))

    def latest_pending(self, email):
        return self._run(
            "SELECT id, code_hash, password_hash, attempts, expires_at FROM verification_codes "
            "WHERE email = %s AND used_at IS NULL ORDER BY created_at DESC LIMIT 1",
            (email,), "one")

    def bump_pending_attempts(self, pending_id):
        self._run("UPDATE verification_codes SET attempts = attempts + 1 WHERE id = %s",
                  (pending_id,))

    def mark_pending_used(self, pending_id):
        self._run("UPDATE verification_codes SET used_at = now() WHERE id = %s", (pending_id,))

    # ----- rate limiting -----
    def record_attempt(self, email, kind, success):
        self._run("INSERT INTO auth_attempts (email, kind, success) VALUES (%s, %s, %s)",
                  (email, kind, success))

    def count_attempts(self, email, kind, minutes, failures_only):
        sql = ("SELECT count(*) AS n FROM auth_attempts WHERE email = %s AND kind = %s "
               "AND created_at > now() - make_interval(mins => %s)")
        if failures_only:
            sql += " AND success = false"
        return self._run(sql, (email, kind, minutes), "one")["n"]

    # ----- password reset -----
    def invalidate_resets(self, email):
        self._run("UPDATE password_resets SET used_at = now() WHERE email = %s AND used_at IS NULL",
                  (email,))

    def create_reset(self, email, code_hash, expires_at):
        self._run("INSERT INTO password_resets (email, code_hash, expires_at) VALUES (%s, %s, %s)",
                  (email, code_hash, expires_at))

    def latest_reset(self, email):
        return self._run(
            "SELECT id, code_hash, attempts, expires_at FROM password_resets "
            "WHERE email = %s AND used_at IS NULL ORDER BY created_at DESC LIMIT 1", (email,), "one")

    def bump_reset_attempts(self, rid):
        self._run("UPDATE password_resets SET attempts = attempts + 1 WHERE id = %s", (rid,))

    def mark_reset_used(self, rid):
        self._run("UPDATE password_resets SET used_at = now() WHERE id = %s", (rid,))

    def set_password(self, email, password_hash):
        self._run("UPDATE users SET password_hash = %s WHERE email = %s", (password_hash, email))

    # ----- login sessions (only a hash of the token is stored) -----
    def create_session(self, user_id, token_hash, expires_at):
        self._run("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                  (token_hash, user_id, expires_at))

    def get_session_user(self, token_hash):
        return self._run(
            "SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = %s AND s.expires_at > now()", (token_hash,), "one")

    def delete_session(self, token_hash):
        self._run("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))

    def delete_user_sessions(self, email):
        self._run("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE email = %s)",
                  (email,))

    # ----- limits and admin -----
    def count_projects_since(self, user_id, hours):
        return self._run(
            "SELECT count(*) AS n FROM research_projects WHERE user_id = %s "
            "AND created_at > now() - make_interval(hours => %s)", (user_id, hours), "one")["n"]

    def admin_users(self):
        return self._run(
            "SELECT u.id, u.email, u.created_at, u.last_login_at, count(p.id) AS projects "
            "FROM users u LEFT JOIN research_projects p ON p.user_id = u.id "
            "GROUP BY u.id ORDER BY u.created_at DESC LIMIT 500", (), "all")

    def admin_delete_user(self, user_id):
        self._run("DELETE FROM users WHERE id = %s", (user_id,))

    # ----- versions -----
    def save_version(self, user_id, project_id, report, note=""):
        """Adds the next version number to a project the user owns. Returns it, or None."""
        row = self._run(
            "INSERT INTO project_versions (project_id, version, report, note) "
            "SELECT p.id, COALESCE((SELECT max(version) FROM project_versions WHERE project_id = p.id), 0) + 1, "
            "%s::jsonb, %s FROM research_projects p WHERE p.id = %s AND p.user_id = %s "
            "RETURNING version", (json.dumps(report, ensure_ascii=False), note, project_id, user_id), "one")
        return row["version"] if row else None

    def list_versions(self, user_id, project_id):
        return self._run(
            "SELECT v.version, v.note, v.created_at FROM project_versions v "
            "JOIN research_projects p ON p.id = v.project_id "
            "WHERE v.project_id = %s AND p.user_id = %s ORDER BY v.version DESC",
            (project_id, user_id), "all")

    def get_version(self, user_id, project_id, version):
        return self._run(
            "SELECT v.version, v.report FROM project_versions v "
            "JOIN research_projects p ON p.id = v.project_id "
            "WHERE v.project_id = %s AND p.user_id = %s AND v.version = %s",
            (project_id, user_id, version), "one")

    def update_project_report(self, user_id, project_id, report):
        self._run("UPDATE research_projects SET report = %s::jsonb WHERE id = %s AND user_id = %s",
                  (json.dumps(report, ensure_ascii=False), project_id, user_id))

    # ----- research projects (always scoped by user_id) -----
    def save_project(self, user_id, topic, template, model, report):
        row = self._run(
            "INSERT INTO research_projects (user_id, topic, template, model, report) "
            "VALUES (%s, %s, %s, %s, %s::jsonb) RETURNING id",
            (user_id, topic, template, model, json.dumps(report, ensure_ascii=False)), "one")
        return row["id"]

    def list_projects(self, user_id):
        return self._run(
            "SELECT id, topic, template, model, created_at FROM research_projects "
            "WHERE user_id = %s ORDER BY created_at DESC LIMIT 200", (user_id,), "all")

    def get_project(self, user_id, project_id):
        return self._run(
            "SELECT id, topic, template, model, report, notes, created_at "
            "FROM research_projects WHERE id = %s AND user_id = %s",
            (project_id, user_id), "one")

    def update_notes(self, user_id, project_id, notes):
        self._run("UPDATE research_projects SET notes = %s WHERE id = %s AND user_id = %s",
                  (notes[:20000], project_id, user_id))

    def delete_project(self, user_id, project_id):
        self._run("DELETE FROM research_projects WHERE id = %s AND user_id = %s",
                  (project_id, user_id))
