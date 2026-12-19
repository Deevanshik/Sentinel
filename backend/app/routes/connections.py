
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

    # Ask Docker Gateway for all containers.
    containers = await docker_gateway_service.get_containers()

    # Register the connection and discovered resources.
    with database_connection() as conn:

        ensure_docker_connection(conn)

        for container in containers:
            upsert_container_resource(conn, container)

        resources = conn.execute(
            """
            SELECT *
            FROM resources
            WHERE connection_id = ?
            ORDER BY name
            """,
            (DOCKER_CONNECTION_ID,)
        ).fetchall()

        return {
            "connection_id": DOCKER_CONNECTION_ID,
            "discovered_count": len(containers),
            "resources": [dict(row) for row in resources]
        }
