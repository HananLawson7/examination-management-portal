import os
import sqlite3
from contextlib import contextmanager

from werkzeug.security import generate_password_hash

import config


class DatabaseError(Exception):
    """Raised when the database cannot be initialised."""


def _connect(db_path=None):
    path = db_path or config.DATABASE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row            # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite needs this on EVERY connection
    return conn


@contextmanager
def db_connection(db_path=None):
    """Commit on success, roll back on any error, always close."""
    conn = _connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def seed_admin(conn):
    """Create the admin only if none exists yet. Safe to call repeatedly."""
    if not (config.ADMIN_EMAIL and config.ADMIN_PASSWORD):
        raise DatabaseError("Admin email and password must not be empty")
    if conn.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone():
        return False
    conn.execute(
        "INSERT INTO users (name, email, password_hash, role, status) "
        "VALUES (?, ?, ?, 'admin', 'active')",
        (config.ADMIN_NAME, config.ADMIN_EMAIL.strip().lower(),
         generate_password_hash(config.ADMIN_PASSWORD)),
    )
    return True


def init_db(db_path=None):
    """Create tables, indexes and triggers from schema.sql, then seed the admin."""
    try:
        with open(config.SCHEMA_PATH, encoding="utf-8") as f:
            script = f.read()
    except OSError as e:
        raise DatabaseError(f"Cannot read schema file {config.SCHEMA_PATH}: {e}") from e

    try:
        with db_connection(db_path) as conn:
            conn.executescript(script)
            return seed_admin(conn)
    except sqlite3.Error as e:
        raise DatabaseError(f"Database initialisation failed: {e}") from e


if __name__ == "__main__":
    import sys
    try:
        created = init_db()
    except DatabaseError as e:
        print(f"ERROR: {e}")
        sys.exit(1)
    print("Database ready:", config.DATABASE)
    print("Admin created." if created else "Admin already exists; left unchanged.")
    if config.ADMIN_PASSWORD == "Admin@123":
        print("NOTE: default admin password in use (fine for local demo).")