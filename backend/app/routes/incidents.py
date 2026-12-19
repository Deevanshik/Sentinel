
import json

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import database_connection

from app.services.incident_service import (
    trigger_manual_investigation
)


router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"]
)


@router.get("")
def list_incidents(
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200)
):
    with database_connection() as conn:

        if status:

            rows = conn.execute(
                """
                SELECT *
                FROM incidents
                WHERE status = ?
                ORDER BY last_seen_at DESC
                LIMIT ?
                """,
                (status, limit)
            ).fetchall()

        else:

            rows = conn.execute(
                """
                SELECT *
                FROM incidents
                ORDER BY last_seen_at DESC
                LIMIT ?
                """,
                (limit,)
            ).fetchall()

        results = []

        for row in rows:

            incident = dict(row)

            incident["metadata"] = json.loads(
                incident.pop("metadata_json")
            )

            results.append(incident)

        return {
            "count": len(results),
            "incidents": results
        }


@router.get("/{incident_id}")
def get_incident(incident_id: str):

    with database_connection() as conn:

        incident = conn.execute(
            """
            SELECT *
            FROM incidents
            WHERE id = ?
            """,
            (incident_id,)
        ).fetchone()

        if not incident:
            raise HTTPException(
                status_code=404,
                detail="Incident not found"
            )

        events = conn.execute(
            """
            SELECT *
            FROM events
            WHERE incident_id = ?
            ORDER BY created_at DESC
            """,
            (incident_id,)
        ).fetchall()

        investigations = conn.execute(
            """
            SELECT *
            FROM investigations
            WHERE incident_id = ?
            ORDER BY created_at DESC
            """,
            (incident_id,)
        ).fetchall()

        return {
            "incident": dict(incident),
            "events": [dict(e) for e in events],
            "investigations": [
                dict(i) for i in investigations
            ]
        }


@router.post("/{incident_id}/investigate")
def investigate_incident(incident_id: str):

    result = trigger_manual_investigation(
        incident_id
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found"
        )

    return {
        "status": "success",
        "message": "Investigation request processed",
        **result
    }
