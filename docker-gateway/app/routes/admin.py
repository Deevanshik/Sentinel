
import os
import secrets

from fastapi import APIRouter, Header, HTTPException

from app.docker_client import client

router = APIRouter(
    prefix="/admin/containers",
    tags=["Privileged Operations"]
)

ADMIN_TOKEN = os.getenv("GATEWAY_ADMIN_TOKEN", "")

ALLOWED_CONTAINERS = {
    name.strip()
    for name in os.getenv(
        "GATEWAY_ALLOWED_MUTATION_CONTAINERS",
        "sentinel-sample-app"
    ).split(",")
    if name.strip()
}


def authorize(token: str | None):
    if not ADMIN_TOKEN:
        raise HTTPException(503, "Admin operations are disabled")

    if not token or not secrets.compare_digest(token, ADMIN_TOKEN):
        raise HTTPException(403, "Unauthorized")


def get_allowed_container(container_id: str):
    try:
        container = client.containers.get(container_id)
    except Exception:
        raise HTTPException(404, "Container not found")

    if container.name not in ALLOWED_CONTAINERS:
        raise HTTPException(403, "Container is not allowed")

    return container


@router.post("/{container_id}/start")
def start_container(
    container_id: str,
    x_admin_token: str | None = Header(default=None)
):
    authorize(x_admin_token)

    container = get_allowed_container(container_id)

    try:
        container.start()
        return {"message": "Container started", "name": container.name}
    except Exception:
        raise HTTPException(409, "Unable to start container")


@router.post("/{container_id}/restart")
def restart_container(
    container_id: str,
    x_admin_token: str | None = Header(default=None)
):
    authorize(x_admin_token)

    container = get_allowed_container(container_id)

    try:
        container.restart(timeout=5)
        return {"message": "Container restarted", "name": container.name}
    except Exception:
        raise HTTPException(409, "Unable to restart container")
