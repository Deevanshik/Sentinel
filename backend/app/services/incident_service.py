
import hashlib
import json
import uuid

from datetime import datetime, timedelta, timezone

from app.database.connection import database_connection


INVESTIGATION_COOLDOWN_SECONDS = 300


def utc_now():
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def generate_fingerprint(source: str, identity: dict):
    """
    Generate a stable fingerprint for an incident.

    Timestamps and other changing information should
    NOT be included in identity.
    """

    raw = json.dumps(
        {
            "source": source,
            "identity": identity
        },
        sort_keys=True
    )

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


def create_investigation(
    conn,
    incident_id: str,
    trigger_type: str
):
    """
    Create an investigation and its corresponding
    background job inside the current transaction.

    This makes investigation creation and job creation
    atomic.
    """

    investigation_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())

    now = utc_now()

    conn.execute(
        """
        INSERT INTO investigations (
            id,
            incident_id,
            status,
            trigger_type,
            created_at
        )
        VALUES (?, ?, 'pending', ?, ?)
        """,
        (
            investigation_id,
            incident_id,
            trigger_type,
            now
        )
    )

    payload = {
        "incident_id": incident_id,
        "investigation_id": investigation_id
    }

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
        VALUES (
            ?, ?, ?,
            'investigate_incident',
            'pending',
            10,
            3,
            ?,
            ?
        )
        """,
        (
            job_id,
            investigation_id,
            incident_id,
            f"investigation:{investigation_id}",
            json.dumps(payload)
        )
    )

    return {
        "investigation_id": investigation_id,
        "job_id": job_id
    }


def ingest_signal(
    source: str,
    source_event_id: str,
    identity: dict,
    title: str,
    description: str,
    severity: str,
    metadata: dict,
    auto_investigate: bool = True
):
    """
    Ingest one external monitoring signal.

    Event deduplication:
        source + source_event_id

    Incident deduplication:
        stable fingerprint

    Investigation deduplication:
        active investigation constraint + cooldown
    """

    fingerprint = generate_fingerprint(
        source,
        identity
    )

    now = utc_now()

    incident_id = None
    investigation = None
    event_inserted = False

    with database_connection() as conn:

        conn.execute("BEGIN IMMEDIATE")

        existing = conn.execute(
            """
            SELECT *
            FROM incidents
            WHERE fingerprint = ?
            """,
            (fingerprint,)
        ).fetchone()

        if existing:

            incident_id = existing["id"]

            conn.execute(
                """
                UPDATE incidents
                SET
                    last_seen_at = ?,
                    status = CASE
                        WHEN status = 'resolved' THEN 'open'
                        ELSE status
                    END,
                    resolved_at = NULL,
                    metadata_json = ?
                WHERE id = ?
                """,
                (
                    now,
                    json.dumps(metadata),
                    incident_id
                )
            )

        else:

            incident_id = str(uuid.uuid4())

            conn.execute(
                """
                INSERT INTO incidents (
                    id,
                    source,
                    fingerprint,
                    title,
                    description,
                    severity,
                    status,
                    first_seen_at,
                    last_seen_at,
                    metadata_json
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?,
                    'open', ?, ?, ?
                )
                """,
                (
                    incident_id,
                    source,
                    fingerprint,
                    title,
                    description,
                    severity,
                    now,
                    now,
                    json.dumps(metadata)
                )
            )

        # Record this external event only once.
        event_result = conn.execute(
            """
            INSERT OR IGNORE INTO events (
                id,
                incident_id,
                event_type,
                source,
                source_event_id,
                message,
                payload_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                incident_id,
                "incident_signal",
                source,
                source_event_id,
                title,
                json.dumps(metadata)
            )
        )

        event_inserted = event_result.rowcount == 1

        if event_inserted:

            conn.execute(
                """
                UPDATE incidents
                SET event_count = event_count + 1
                WHERE id = ?
                """,
                (incident_id,)
            )

        # Automatically schedule an investigation
        # only for a newly recorded event.
        if auto_investigate and event_inserted:

            incident = conn.execute(
                """
                SELECT last_investigated_at
                FROM incidents
                WHERE id = ?
                """,
                (incident_id,)
            ).fetchone()

            active_investigation = conn.execute(
                """
                SELECT id
                FROM investigations
                WHERE incident_id = ?
                  AND status IN ('pending', 'running')
                LIMIT 1
                """,
                (incident_id,)
            ).fetchone()

            cooldown_expired = True

            last_investigated = incident[
                "last_investigated_at"
            ]

            if last_investigated:

                last_time = datetime.strptime(
                    last_investigated,
                    "%Y-%m-%d %H:%M:%S"
                ).replace(tzinfo=timezone.utc)

                cooldown_expired = (
                    datetime.now(timezone.utc) - last_time
                    >= timedelta(
                        seconds=INVESTIGATION_COOLDOWN_SECONDS
                    )
                )

            if not active_investigation and cooldown_expired:

                investigation = create_investigation(
                    conn,
                    incident_id,
                    "automatic"
                )

                conn.execute(
                    """
                    UPDATE incidents
                    SET last_investigated_at = ?
                    WHERE id = ?
                    """,
                    (now, incident_id)
                )

    return {
        "incident_id": incident_id,
        "fingerprint": fingerprint,
        "event_inserted": event_inserted,
        "investigation": investigation
    }


def trigger_manual_investigation(incident_id: str):
    """
    Manually trigger an investigation.

    Manual triggers bypass cooldown but cannot create
    a second simultaneous investigation for the same
    incident.
    """

    with database_connection() as conn:

        conn.execute("BEGIN IMMEDIATE")

        incident = conn.execute(
            """
            SELECT id
            FROM incidents
            WHERE id = ?
            """,
            (incident_id,)
        ).fetchone()

        if not incident:
            return None

        active = conn.execute(
            """
            SELECT id, status
            FROM investigations
            WHERE incident_id = ?
              AND status IN ('pending', 'running')
            LIMIT 1
            """,
            (incident_id,)
        ).fetchone()

        if active:
            return {
                "investigation_id": active["id"],
                "already_running": True
            }

        result = create_investigation(
            conn,
            incident_id,
            "manual"
        )

        conn.execute(
            """
            UPDATE incidents
            SET last_investigated_at = ?
            WHERE id = ?
            """,
            (utc_now(), incident_id)
        )

        return {
            **result,
            "already_running": False
        }
