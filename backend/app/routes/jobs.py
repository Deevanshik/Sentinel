
import json

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import database_connection


router = APIRouter(prefix="/jobs", tags=["Jobs"])


def serialize_job(row):
    job = dict(row)

    job.pop("lease_token", None)

    raw_payload = job.pop("payload_json", None)
    job["payload"] = json.loads(raw_payload or "{}")

    return job


@router.get("")
def list_jobs(
    status: str | None = None,
    job_type: str | None = None,
    incident_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500)
):
    query = "SELECT * FROM jobs WHERE 1=1"
    params = []

    if status:
        query += " AND status = ?"
        params.append(status)

    if job_type:
        query += " AND job_type = ?"
        params.append(job_type)

    if incident_id:
        query += " AND incident_id = ?"
        params.append(incident_id)

    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with database_connection() as conn:
        rows = conn.execute(query, params).fetchall()

        jobs = [
            serialize_job(row)
            for row in rows
        ]

        return {
            "count": len(jobs),
            "jobs": jobs
        }


@router.get("/{job_id}")
def get_job(job_id: str):
    with database_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM jobs
            WHERE id = ?
            """,
            (job_id,)
        ).fetchone()

        if not row:
            raise HTTPException(
                status_code=404,
                detail="Job not found"
            )

        job = serialize_job(row)

        investigation = None

        if job["investigation_id"]:
            investigation_row = conn.execute(
                """
                SELECT id, incident_id, status, trigger_type,
                       started_at, completed_at, created_at
                FROM investigations
                WHERE id = ?
                """,
                (job["investigation_id"],)
            ).fetchone()

            if investigation_row:
                investigation = dict(investigation_row)

        return {
            "job": job,
            "investigation": investigation
        }
