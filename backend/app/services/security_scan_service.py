
import json
import uuid

from datetime import datetime, timezone

from fastapi import HTTPException

from app.core.config import settings
from app.database.connection import database_connection
from app.services.docker_gateway_service import docker_gateway_service
from app.services.security_scanner import scan_container


DOCKER_CONNECTION_ID = "docker-local"


def utc_now():
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def ensure_docker_connection(conn):
    """
    Ensure that Sentinel has a database record
    representing its Docker Gateway connection.
    """

    now = utc_now()

    conn.execute(
        """
        INSERT INTO connections (
            id,
            name,
            connection_type,
            endpoint,
            status,
            config_json,
            last_checked_at,
            created_at,
            updated_at
        )
        VALUES (?, ?, 'docker', ?, 'connected', '{}', ?, ?, ?)

        ON CONFLICT(id) DO UPDATE SET
            endpoint = excluded.endpoint,
            status = 'connected',
            last_checked_at = excluded.last_checked_at,
            updated_at = excluded.updated_at
        """,
        (
            DOCKER_CONNECTION_ID,
            "Local Docker Gateway",
            settings.DOCKER_GATEWAY_URL,
            now,
            now,
            now
        )
    )


def upsert_container_resource(conn, container):
    """
    Insert or update a Docker container in resources.

    Docker container ID is the external identity.
    """

    now = utc_now()

    external_id = container["id"]

    conn.execute(
        """
        INSERT INTO resources (
            id,
            connection_id,
            resource_type,
            external_id,
            name,
            status,
            metadata_json,
            discovered_at,
            updated_at
        )
        VALUES (?, ?, 'container', ?, ?, ?, ?, ?, ?)

        ON CONFLICT(connection_id, external_id) DO UPDATE SET
            name = excluded.name,
            status = excluded.status,
            metadata_json = excluded.metadata_json,
            updated_at = excluded.updated_at
        """,
        (
            str(uuid.uuid4()),
            DOCKER_CONNECTION_ID,
            external_id,
            container.get("name"),
            container.get("status"),
            json.dumps({
                "image": container.get("image"),
                "short_id": container.get("short_id")
            }),
            now,
            now
        )
    )

    resource = conn.execute(
        """
        SELECT id
        FROM resources
        WHERE connection_id = ?
          AND external_id = ?
        """,
        (
            DOCKER_CONNECTION_ID,
            external_id
        )
    ).fetchone()

    return resource["id"]


async def run_security_scan():
    """
    Run all deterministic security checks against
    Docker containers and persist the results.

    A scan can be:
        completed - every container scanned successfully
        partial   - some containers could not be scanned
        failed    - the overall scan could not run
    """

    scan_id = str(uuid.uuid4())
    started_at = utc_now()

    # Ensure the connection and create the scan record.
    with database_connection() as conn:

        ensure_docker_connection(conn)

        conn.execute(
            """
            INSERT INTO security_scans (
                id,
                connection_id,
                status,
                started_at,
                total_findings,
                summary_json
            )
            VALUES (?, ?, 'running', ?, 0, '{}')
            """,
            (
                scan_id,
                DOCKER_CONNECTION_ID,
                started_at
            )
        )

    try:

        containers = await docker_gateway_service.get_containers()

        total_findings = 0
        containers_scanned = 0
        containers_failed = 0
        findings_by_severity = {}
        errors = []

        for container in containers:

            container_id = container["id"]

            try:

                config = (
                    await docker_gateway_service.get_container_config(
                        container_id
                    )
                )

                findings = scan_container(config)

                # Persist the resource and its findings together.
                with database_connection() as conn:

                    resource_id = upsert_container_resource(
                        conn,
                        container
                    )

                    for finding in findings:

                        conn.execute(
                            """
                            INSERT INTO security_findings (
                                id,
                                scan_id,
                                resource_id,
                                rule_id,
                                title,
                                description,
                                severity,
                                status,
                                evidence_json,
                                detected_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                            """,
                            (
                                str(uuid.uuid4()),
                                scan_id,
                                resource_id,
                                finding["rule_id"],
                                finding["title"],
                                finding["description"],
                                finding["severity"],
                                json.dumps(finding["evidence"]),
                                utc_now()
                            )
                        )

                containers_scanned += 1
                total_findings += len(findings)

                for finding in findings:

                    severity = finding["severity"]

                    findings_by_severity[severity] = (
                        findings_by_severity.get(severity, 0) + 1
                    )

            except Exception as exc:

                containers_failed += 1

                errors.append({
                    "container_id": container_id,
                    "error": str(exc)
                })

        completed_at = utc_now()

        status = (
            "partial" if containers_failed > 0
            else "completed"
        )

        summary = {
            "containers_discovered": len(containers),
            "containers_scanned": containers_scanned,
            "containers_failed": containers_failed,
            "total_findings": total_findings,
            "findings_by_severity": findings_by_severity,
            "errors": errors
        }

        with database_connection() as conn:

            conn.execute(
                """
                UPDATE security_scans
                SET
                    status = ?,
                    completed_at = ?,
                    total_findings = ?,
                    summary_json = ?
                WHERE id = ?
                """,
                (
                    status,
                    completed_at,
                    total_findings,
                    json.dumps(summary),
                    scan_id
                )
            )

        return {
            "scan_id": scan_id,
            "status": status,
            "started_at": started_at,
            "completed_at": completed_at,
            **summary
        }

    except Exception as exc:

        with database_connection() as conn:

            conn.execute(
                """
                UPDATE security_scans
                SET
                    status = 'failed',
                    completed_at = ?,
                    summary_json = ?
                WHERE id = ?
                """,
                (
                    utc_now(),
                    json.dumps({
                        "error": str(exc)
                    }),
                    scan_id
                )
            )

        raise
