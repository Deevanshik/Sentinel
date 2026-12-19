
import json

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import database_connection


router = APIRouter(
    prefix="/investigations",
    tags=["Investigations"]
)


def serialize_investigation(row):
    investigation = dict(row)

    for field in ("report_json", "checkpoint_json"):
        raw_value = investigation.pop(field, None)
        investigation[field.replace("_json", "")] = (
            json.loads(raw_value) if raw_value else None
        )

    return investigation


@router.get("")
def list_investigations(
    status: str | None = None,
    incident_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500)
):
    query = "SELECT * FROM investigations WHERE 1=1"
    params = []

    if status:
        query += " AND status = ?"
        params.append(status)

    if incident_id:
        query += " AND incident_id = ?"
        params.append(incident_id)

    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with database_connection() as conn:
        rows = conn.execute(query, params).fetchall()

        investigations = [
            serialize_investigation(row)
            for row in rows
        ]

        return {
            "count": len(investigations),
            "investigations": investigations
        }


@router.get("/{investigation_id}")
def get_investigation(investigation_id: str):
    with database_connection() as conn:

        row = conn.execute(
            """
            SELECT *
            FROM investigations
            WHERE id = ?
            """,
            (investigation_id,)
        ).fetchone()

        if not row:
            raise HTTPException(
                status_code=404,
                detail="Investigation not found"
            )

        investigation = serialize_investigation(row)

        incident = None

        if investigation["incident_id"]:
            incident_row = conn.execute(
                """
                SELECT *
                FROM incidents
                WHERE id = ?
                """,
                (investigation["incident_id"],)
            ).fetchone()

            if incident_row:
                incident = dict(incident_row)
                incident["metadata"] = json.loads(
                    incident.pop("metadata_json") or "{}"
                )

        events = conn.execute(
            """
            SELECT *
            FROM events
            WHERE investigation_id = ?
            ORDER BY created_at ASC
            """,
            (investigation_id,)
        ).fetchall()

        investigation_events = []

        for event_row in events:
            event = dict(event_row)
            event["payload"] = json.loads(
                event.pop("payload_json") or "{}"
            )
            investigation_events.append(event)

        return {
            "investigation": investigation,
            "incident": incident,
            "events": investigation_events
        }
