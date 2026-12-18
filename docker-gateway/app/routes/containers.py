
from fastapi import APIRouter, HTTPException, Query

from app.docker_client import client

router = APIRouter(prefix="/containers", tags=["Containers"])


@router.get("")
def list_containers(all: bool = True):
    containers = client.containers.list(all=all)

    return [
        {
            "id": c.id,
            "name": c.name,
            "image": c.image.tags,
            "status": c.status,
            "short_id": c.short_id,
        }
        for c in containers
    ]


@router.get("/{container_id}")
def inspect_container(container_id: str):
    try:
        container = client.containers.get(container_id)
        data = container.attrs

        return {
            "id": container.id,
            "name": container.name,
            "status": container.status,
            "image": data["Config"]["Image"],
            "created": data["Created"],
            "started_at": data["State"]["StartedAt"],
            "finished_at": data["State"]["FinishedAt"],
            "exit_code": data["State"]["ExitCode"],
            "state": data["State"],
        }

    except docker.errors.NotFound:
        raise HTTPException(404, "Container not found")


@router.get("/{container_id}/logs")
def get_container_logs(
    container_id: str,
    tail: int = Query(default=100, ge=1, le=1000)
):
    try:
        container = client.containers.get(container_id)

        logs = container.logs(
            stdout=True,
            stderr=True,
            tail=tail,
            timestamps=True
        )

        return {
            "container_id": container.id,
            "logs": logs.decode(
                "utf-8", errors="replace"
            )
        }

    except docker.errors.NotFound:
        raise HTTPException(404, "Container not found")


@router.get("/{container_id}/config")
def get_container_config(container_id: str):
    try:
        container = client.containers.get(container_id)
        data = container.attrs

        config = data["Config"]
        host = data["HostConfig"]

        # Never expose environment variable values.
        env_names = []

        for item in config.get("Env", []):
            env_names.append(item.split("=", 1)[0])

        return {
            "image": config.get("Image"),
            "command": config.get("Cmd"),
            "entrypoint": config.get("Entrypoint"),
            "environment_variable_names": env_names,
            "ports": config.get("ExposedPorts"),
            "restart_policy": host.get("RestartPolicy"),
            "memory_limit_bytes": host.get("Memory"),
            "cpu_shares": host.get("CpuShares"),
        }

    except docker.errors.NotFound:
        raise HTTPException(404, "Container not found")
