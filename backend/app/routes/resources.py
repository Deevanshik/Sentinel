
import json

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import database_connection
from app.services.docker_gateway_service import docker_gateway_service

from app.services.container_context_service import (
    get_container_context
)

from app.services.telemetry_coverage_service import (
    get_telemetry_coverage
)

router = APIRouter(prefix="/resources", tags=["Resources"])


@router.get("")
def list_resources(
    connection_id: str | None = None,
    resource_type: str | None = None,
    status: str | None = None,
    include_removed: bool = False,
    limit: int = Query(default=100, ge=1, le=500)
):
    query = "SELECT * FROM resources WHERE 1=1"
    params = []

    if connection_id:
        query += " AND connection_id = ?"
        params.append(connection_id)

    if resource_type:
        query += " AND resource_type = ?"
        params.append(resource_type)

    if status:
        query += " AND status = ?"
        params.append(status)

    elif not include_removed:

        query += " AND (status != ? OR status IS NULL)"
        params.append("removed")

    query += " ORDER BY name LIMIT ?"
    params.append(limit)

    with database_connection() as conn:
        rows = conn.execute(query, params).fetchall()

        resources = []

        for row in rows:
            resource = dict(row)
            resource["metadata"] = json.loads(
                resource.pop("metadata_json") or "{}"
            )
            resources.append(resource)

        return {
            "count": len(resources),
            "resources": resources
        }


@router.get("/{resource_id}")
async def get_resource(resource_id: str):
    with database_connection() as conn:
        row = conn.execute(
            "SELECT * FROM resources WHERE id = ?",
            (resource_id,)
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Resource not found")

        resource = dict(row)
        resource["metadata"] = json.loads(
            resource.pop("metadata_json") or "{}"
        )

    if resource["status"] == "removed":

        resource["live_details"] = None
        resource["config"] = None
        resource["stats"] = None

        resource["stats_available"] = False

        resource["stats_unavailable_reason"] = (
            "Container no longer exists in Docker"
        )

        return resource    

    if resource["resource_type"] == "container":

        container_id = resource["external_id"]

        context = await get_container_context(container_id)

        config = await (
            docker_gateway_service.get_container_config(
                container_id
            )
        )

        resource["status"] = context["details"]["status"]

        resource["live_details"] = context["details"]
        resource["config"] = config

        resource["stats"] = context["live_metrics"]["data"]

        resource["stats_available"] = (
            context["live_metrics"]["available"]
        )

        resource["stats_unavailable_reason"] = (
            context["live_metrics"]["reason"]
        )
    return resource

@router.get("/{resource_id}/logs")
async def get_resource_logs(
    resource_id: str,
    tail: int = Query(default=100, ge=1, le=1000)
):

    with database_connection() as conn:

        resource = conn.execute(
            """
            SELECT external_id, resource_type
            FROM resources
            WHERE id = ?
            """,
            (resource_id,)
        ).fetchone()

    if resource is None:

        raise HTTPException(
            status_code=404,
            detail="Resource not found"
        )

    if resource["resource_type"] != "container":

        raise HTTPException(
            status_code=400,
            detail="Resource is not a Docker container"
        )

    return await docker_gateway_service.get_container_logs(
        resource["external_id"],
        tail=tail
    )

@router.get("/{resource_id}/telemetry")
async def get_resource_telemetry(resource_id: str):

    with database_connection() as conn:

        resource = conn.execute(
            """
            SELECT external_id, resource_type
            FROM resources
            WHERE id = ?
            """,
            (resource_id,)
        ).fetchone()

    if resource is None:

        raise HTTPException(
            status_code=404,
            detail="Resource not found"
        )

    if resource["resource_type"] != "container":

        raise HTTPException(
            status_code=400,
            detail="Unsupported resource type"
        )

    return await get_telemetry_coverage(
        resource["external_id"]
    )