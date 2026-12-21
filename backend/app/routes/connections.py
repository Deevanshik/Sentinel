
import json

from fastapi import APIRouter, HTTPException

from app.database.connection import database_connection
from app.services.docker_gateway_service import docker_gateway_service
from app.services.security_scan_service import (
    ensure_docker_connection,
    upsert_container_resource,
    DOCKER_CONNECTION_ID
)


router = APIRouter(
    prefix="/connections",
    tags=["Connections"]
)


@router.get("")
def list_connections():

    with database_connection() as conn:

        rows = conn.execute(
            """
            SELECT *
            FROM connections
            ORDER BY created_at DESC
            """
        ).fetchall()

        connections = []

        for row in rows:

            connection = dict(row)

            connection["config"] = json.loads(
                connection.pop("config_json") or "{}"
            )

            connections.append(connection)

        return {
            "count": len(connections),
            "connections": connections
        }


@router.post("/docker/discover")
async def discover_docker_resources():

    # Retrieve all running and stopped containers.
    containers = await docker_gateway_service.get_containers()

    current_ids = {
        container["id"]
        for container in containers
    }

    with database_connection() as conn:

        ensure_docker_connection(conn)

        # Insert new resources and update existing ones.
        for container in containers:
            upsert_container_resource(conn, container)

        # Retrieve previously known resources.
        existing_resources = conn.execute(
            """
            SELECT id, external_id
            FROM resources
            WHERE connection_id = ?
              AND resource_type = 'container'
              AND status IS NOT 'removed'
            """,
            (DOCKER_CONNECTION_ID,)
        ).fetchall()

        removed_resources = [
            (resource["id"],)
            for resource in existing_resources
            if resource["external_id"] not in current_ids
        ]

        # Preserve historical records.
        if removed_resources:

            conn.executemany(
                """
                UPDATE resources
                SET status = 'removed',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                removed_resources
            )

        # Return currently existing resources.
        resources = conn.execute(
            """
            SELECT *
            FROM resources
            WHERE connection_id = ?
              AND resource_type = 'container'
              AND status IS NOT 'removed'
            ORDER BY name
            """,
            (DOCKER_CONNECTION_ID,)
        ).fetchall()

        return {
            "connection_id": DOCKER_CONNECTION_ID,
            "discovered_count": len(containers),
            "removed_count": len(removed_resources),
            "resources": [
                dict(row)
                for row in resources
            ]
        }