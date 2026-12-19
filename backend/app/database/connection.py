
import sqlite3
from pathlib import Path
from contextlib import contextmanager

from app.core.config import settings


DATABASE_PATH = Path(settings.DATABASE_PATH)


def get_connection():
    """
    Create a new SQLite connection with
    foreign-key enforcement enabled.
    """

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )

    connection.row_factory = sqlite3.Row

    # Foreign keys must be enabled on every connection.
    connection.execute("PRAGMA foreign_keys = ON")

    # Wait up to 30 seconds if another writer holds a lock.
    connection.execute("PRAGMA busy_timeout = 30000")

    # Good default for WAL-based local persistence.
    connection.execute("PRAGMA synchronous = NORMAL")

    return connection


@contextmanager
def database_connection():
    """
    Provide a connection that automatically commits
    or rolls back and always closes.
    """

    connection = get_connection()

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def apply_migrations(connection):
    """
    Apply pending database migrations.
    Each migration is applied only once.
    """

    migration_dir = Path(__file__).parent / "migrations"

    migrations = [
        (2, "002_job_queue.sql"),
        (3, "003_incident_ingestion.sql"),
    ]

    for version, filename in migrations:

        result = connection.execute(
            """
            SELECT 1
            FROM schema_migrations
            WHERE version = ?
            """,
            (version,)
        ).fetchone()

        if result:
            continue

        migration_path = migration_dir / filename

        if not migration_path.exists():
            raise RuntimeError(
                f"Migration file missing: {filename}"
            )

        print(f"Applying migration {version}: {filename}")

        connection.executescript(
            migration_path.read_text(encoding="utf-8")
        )

        print(f"Migration {version} applied successfully")

def init_database():
    """
    Initialize SQLite, enable WAL mode,
    and create the initial database schema.
    """

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = get_connection()

    try:
        # WAL is persistent for this database.
        result = connection.execute(
            "PRAGMA journal_mode = WAL"
        ).fetchone()

        if result[0].lower() != "wal":
            raise RuntimeError(
                "Failed to enable SQLite WAL mode"
            )

        schema_path = Path(__file__).parent / "schema.sql"

        schema = schema_path.read_text(encoding="utf-8")

        connection.executescript(schema)

        apply_migrations(connection)

        print(
            f"Database initialized: {DATABASE_PATH}"
        )

    finally:
        connection.close()
