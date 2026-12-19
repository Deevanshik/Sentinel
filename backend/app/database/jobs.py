
import json
import uuid
from datetime import datetime, timedelta, timezone

from app.database.connection import database_connection


def utc_now():
    """Return the current UTC time in SQLite-compatible format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def enqueue_job(
    job_type: str,
    payload: dict,
    idempotency_key: str | None = None,
    priority: int = 0,
    max_attempts: int = 3,
    investigation_id: str | None = None,
    incident_id: str | None = None,
):
    """
    Insert a new job into SQLite.

    If an idempotency key already exists, return the
    existing job instead of creating a duplicate.
    """

    job_id = str(uuid.uuid4())

    with database_connection() as conn:
        # Prevent concurrent enqueue operations from racing.
        conn.execute("BEGIN IMMEDIATE")

        if idempotency_key:
            existing = conn.execute(
                """
                SELECT *
                FROM jobs
                WHERE idempotency_key = ?
                """,
                (idempotency_key,)
            ).fetchone()

            if existing:
                return dict(existing)

        conn.execute(
            """
            INSERT INTO jobs (
                id,
                investigation_id,
                incident_id,
                job_type,
                status,
                priority,
                max_attempts,
                idempotency_key,
                payload_json
            )
            VALUES (?, ?, ?, ?, 'pending', ?, ?, ?, ?)
            """,
            (
                job_id,
                investigation_id,
                incident_id,
                job_type,
                priority,
                max_attempts,
                idempotency_key,
                json.dumps(payload),
            )
        )

        job = conn.execute(
            "SELECT * FROM jobs WHERE id = ?",
            (job_id,)
        ).fetchone()

        return dict(job)


def claim_job(worker_id: str, lease_seconds: int = 60):
    """
    Atomically claim the highest-priority available job.

    Returns the claimed job, or None if no job is available.
    """

    if lease_seconds <= 0:
        raise ValueError("lease_seconds must be positive")

    now = datetime.now(timezone.utc)
    current_time = now.strftime("%Y-%m-%d %H:%M:%S")

    lease_expiry = (
        now + timedelta(seconds=lease_seconds)
    ).strftime("%Y-%m-%d %H:%M:%S")

    lease_token = str(uuid.uuid4())

    with database_connection() as conn:
        # Acquire SQLite's write lock before selecting a job.
        conn.execute("BEGIN IMMEDIATE")

        job = conn.execute(
            """
            SELECT *
            FROM jobs
            WHERE status = 'pending'
              AND available_at <= ?
              AND attempts < max_attempts
            ORDER BY priority DESC, created_at ASC
            LIMIT 1
            """,
            (current_time,)
        ).fetchone()

        if job is None:
            return None

        conn.execute(
            """
            UPDATE jobs
            SET
                status = 'running',
                claimed_by = ?,
                lease_token = ?,
                lease_expires_at = ?,
                last_heartbeat_at = ?,
                attempts = attempts + 1,
                updated_at = ?
            WHERE id = ?
              AND status = 'pending'
            """,
            (
                worker_id,
                lease_token,
                lease_expiry,
                current_time,
                current_time,
                job["id"],
            )
        )

        claimed_job = conn.execute(
            "SELECT * FROM jobs WHERE id = ?",
            (job["id"],)
        ).fetchone()

        return dict(claimed_job)
