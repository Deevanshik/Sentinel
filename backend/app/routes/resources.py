
import json

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import database_connection
from app.services.docker_gateway_service import docker_gateway_service


router = APIRouter(prefix="/resources", tags=["Resources"])


@router.get("")
def list_resources(
    connection_id: str | None = None,
    resource_type: str | None = None,
    status: str | None = None,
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

    if resource["resource_type"] == "container":
        container_id = resource["external_id"]

        details = await docker_gateway_service.get_container_details(
            container_id
        )
        config = await docker_gateway_service.get_container_config(
            container_id
        )
        stats = await docker_gateway_service.get_container_stats(
            container_id
        )

        resource["live_details"] = details
        resource["config"] = config
        resource["stats"] = stats

    return resource
