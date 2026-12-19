import time

import json
import logging
from datetime import datetime, timezone

import httpx

from app.core.config import settings
from app.database.connection import database_connection


logger = logging.getLogger(__name__)


def handle_investigation_job(job, report_progress):

    payload = json.loads(job["payload_json"])

    incident_id = payload["incident_id"]

    investigation_id = payload["investigation_id"]

    report_progress(10, "Loading incident information")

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
            raise ValueError(
                f"Incident not found: {incident_id}"
            )

        conn.execute(
            """
            UPDATE investigations
            SET
                status = 'running',
                started_at = ?
            WHERE id = ?
            """,
            (
                datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                investigation_id
            )
        )

    metadata = json.loads(
        incident["metadata_json"]
    )

    report_progress(30, "Collecting available evidence")

    docker_evidence = None

    container_id = metadata.get("container_id")

    if container_id:

        base_url = settings.DOCKER_GATEWAY_URL.rstrip("/")

        with httpx.Client(
            timeout=settings.REQUEST_TIMEOUT
        ) as client:

            inspection = client.get(
                f"{base_url}/containers/{container_id}"
            )

            logs = client.get(
                f"{base_url}/containers/{container_id}/logs",
                params={"tail": 100}
            )

            docker_evidence = {
                "inspection": (
                    inspection.json()
                    if inspection.status_code == 200
                    else {
                        "error": inspection.text,
                        "status_code": inspection.status_code
                    }
                ),
                "logs": (
                    logs.json()
                    if logs.status_code == 200
                    else {
                        "error": logs.text,
                        "status_code": logs.status_code
                    }
                )
            }

    report_progress(70, "Preparing investigation report")

    report = {
        "incident": {
            "id": incident["id"],
            "title": incident["title"],
            "description": incident["description"],
            "severity": incident["severity"],
            "source": incident["source"],
            "metadata": metadata
        },
        "docker_evidence": docker_evidence,
        "collected_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "analysis": {
            "status": "evidence_collected",
            "message": (
                "Deterministic evidence collection completed. "
                "Root-cause analysis is not yet implemented."
            )
        }
    }

    with database_connection() as conn:

        conn.execute(
            """
            UPDATE investigations
            SET
                status = 'completed',
                completed_at = ?,
                report_json = ?
            WHERE id = ?
            """,
            (
                datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                json.dumps(report),
                investigation_id
            )
        )

    report_progress(100, "Investigation completed")

    logger.info(
        "Investigation completed: %s",
        investigation_id
    )


# Map job types to their respective handlers.

def handle_test_job(job, report_progress):
    """
    Temporary handler to test the background worker.

    In the future, handlers will perform actual
    monitoring and investigation operations.
    """

    payload = json.loads(job["payload_json"])

    message = payload.get(
        "message",
        "Processing test job"
    )

    print(f"Executing job: {job['id']}")
    print(f"Message: {message}")

    report_progress(20, "Starting job")

    time.sleep(2)

    report_progress(50, "Processing job")

    time.sleep(2)

    report_progress(80, "Finalizing job")

    time.sleep(2)

    print(f"Job execution finished: {job['id']}")

JOB_HANDLERS = {
    "test": handle_test_job,
    "investigate_incident": handle_investigation_job
}