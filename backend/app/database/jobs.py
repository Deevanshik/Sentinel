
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

def renew_lease(
    job_id: str,
    lease_token: str,
    lease_seconds: int = 60,
):
    """
    Extend the lease of a currently owned job.

    A worker cannot renew an expired or replaced lease.
    """

    if lease_seconds <= 0:
        raise ValueError("lease_seconds must be positive")

    now = datetime.now(timezone.utc)
    current_time = now.strftime("%Y-%m-%d %H:%M:%S")

    new_expiry = (
        now + timedelta(seconds=lease_seconds)
    ).strftime("%Y-%m-%d %H:%M:%S")

    with database_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        result = conn.execute(
            """
            UPDATE jobs
            SET
                lease_expires_at = ?,
                last_heartbeat_at = ?,
                updated_at = ?
            WHERE id = ?
              AND status = 'running'
              AND lease_token = ?
              AND lease_expires_at > ?
            """,
            (
                new_expiry,
                current_time,
                current_time,
                job_id,
                lease_token,
                current_time,
            )
        )

        return result.rowcount == 1


def update_job_progress(
    job_id: str,
    lease_token: str,
    progress: int,
    message: str | None = None,
):
    """
    Update job progress only if the worker
    still owns a valid lease.
    """

    if not 0 <= progress <= 100:
        raise ValueError("Progress must be between 0 and 100")

    current_time = utc_now()

    with database_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        result = conn.execute(
            """
            UPDATE jobs
            SET
                progress = ?,
                progress_message = ?,
                updated_at = ?
            WHERE id = ?
              AND status = 'running'
              AND lease_token = ?
              AND lease_expires_at > ?
            """,
            (
                progress,
                message,
                current_time,
                job_id,
                lease_token,
                current_time,
            )
        )

        return result.rowcount == 1


def complete_job(
    job_id: str,
    lease_token: str,
):
    """
    Mark a job as completed if the worker
    still owns a valid lease.
    """

    current_time = utc_now()

    with database_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        result = conn.execute(
            """
            UPDATE jobs
            SET
                status = 'completed',
                progress = 100,
                progress_message = 'Completed',
                completed_at = ?,
                updated_at = ?,
                claimed_by = NULL,
                lease_token = NULL,
                lease_expires_at = NULL,
                last_heartbeat_at = NULL
            WHERE id = ?
              AND status = 'running'
              AND lease_token = ?
              AND lease_expires_at > ?
            """,
            (
                current_time,
                current_time,
                job_id,
                lease_token,
                current_time,
            )
        )

        return result.rowcount == 1


def fail_job(
    job_id: str,
    lease_token: str,
    error_message: str,
):
    """
    Retry a failed job if attempts remain.
    Otherwise, permanently mark it as failed.
    """

    now = datetime.now(timezone.utc)
    current_time = now.strftime("%Y-%m-%d %H:%M:%S")

    with database_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        job = conn.execute(
            """
            SELECT attempts, max_attempts, investigation_id
            FROM jobs
            WHERE id = ?
              AND status = 'running'
              AND lease_token = ?
              AND lease_expires_at > ?
            """,
            (job_id, lease_token, current_time)
        ).fetchone()

        # The worker no longer owns a valid lease.
        if job is None:
            return False

        if job["attempts"] < job["max_attempts"]:
            # Exponential backoff: 2, 4, 8, 16... seconds.
            retry_delay = min(2 ** job["attempts"], 300)

            retry_time = (
                now + timedelta(seconds=retry_delay)
            ).strftime("%Y-%m-%d %H:%M:%S")

            conn.execute(
                """
                UPDATE jobs
                SET
                    status = 'pending',
                    available_at = ?,
                    last_error = ?,
                    updated_at = ?,
                    claimed_by = NULL,
                    lease_token = NULL,
                    lease_expires_at = NULL,
                    last_heartbeat_at = NULL,
                    progress = 0,
                    progress_message = 'Retry scheduled'
                WHERE id = ?
                """,
                (
                    retry_time,
                    error_message,
                    current_time,
                    job_id,
                )
            )

        else:
            conn.execute(
                """
                UPDATE jobs
                SET
                    status = 'failed',
                    last_error = ?,
                    completed_at = ?,
                    updated_at = ?,
                    claimed_by = NULL,
                    lease_token = NULL,
                    lease_expires_at = NULL,
                    last_heartbeat_at = NULL,
                    progress_message = 'Failed'
                WHERE id = ?
                """,
                (
                    error_message,
                    current_time,
                    current_time,
                    job_id,
                )
            )

            if job["investigation_id"]:
                conn.execute(
                    """
                    UPDATE investigations
                    SET
                        status = 'failed',
                        completed_at = ?
                    WHERE id = ?
                    """,
                    (
                        current_time,
                        job["investigation_id"]
                    )
                )
        return True

def recover_expired_jobs():
    """
    Recover jobs whose worker leases have expired.

    Jobs with attempts remaining are returned to pending.
    Jobs that exhausted their attempts are marked failed.

    Returns the number of recovered jobs.
    """

    current_time = utc_now()

    recovered_count = 0

    with database_connection() as conn:
        # Prevent concurrent recovery operations from
        # modifying the same jobs simultaneously.
        conn.execute("BEGIN IMMEDIATE")

        expired_jobs = conn.execute(
            """
            SELECT id, attempts, max_attempts, investigation_id
            FROM jobs
            WHERE status = 'running'
              AND lease_expires_at <= ?
            """,
            (current_time,)
        ).fetchall()

        for job in expired_jobs:

            if job["attempts"] < job["max_attempts"]:

                # Return the job to the queue.
                conn.execute(
                    """
                    UPDATE jobs
                    SET
                        status = 'pending',
                        available_at = ?,
                        claimed_by = NULL,
                        lease_token = NULL,
                        lease_expires_at = NULL,
                        last_heartbeat_at = NULL,
                        progress = 0,
                        progress_message = 'Recovered after lease expiry',
                        last_error = 'Worker lease expired',
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        current_time,
                        current_time,
                        job["id"],
                    )
                )

            else:

                # No attempts remain.
                conn.execute(
                    """
                    UPDATE jobs
                    SET
                        status = 'failed',
                        claimed_by = NULL,
                        lease_token = NULL,
                        lease_expires_at = NULL,
                        last_heartbeat_at = NULL,
                        progress_message = 'Failed: worker lease expired',
                        last_error = 'Worker lease expired; maximum attempts reached',
                        completed_at = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        current_time,
                        current_time,
                        job["id"],
                    )
                )

                if job["investigation_id"]:
                    conn.execute(
                        """
                        UPDATE investigations
                        SET
                            status = 'failed',
                            completed_at = ?
                        WHERE id = ?
                        """,
                        (
                            current_time,
                            job["investigation_id"]
                        )
                    )

            recovered_count += 1

    return recovered_count
