import docker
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
            "image": c.attrs.get("Image", "unknown"),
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
            "restart_count": data.get("RestartCount", 0),
        }

    except docker.errors.NotFound:
        raise HTTPException(404, "Container not found")


@router.get("/{container_id}/stats")
def get_container_stats(container_id: str):
    try:
        container = client.containers.get(container_id)

        # Docker stats are meaningful for running containers.
        if container.status != "running":
            raise HTTPException(
                status_code=409,
                detail="Container is not running"
            )

        # Fetch one snapshot instead of streaming continuously.
        stats = container.stats(stream=False)

        # -----------------------------
        # CPU METRICS
        # -----------------------------

        cpu_stats = stats.get("cpu_stats", {})
        precpu_stats = stats.get("precpu_stats", {})

        cpu_usage = cpu_stats.get("cpu_usage", {})
        precpu_usage = precpu_stats.get("cpu_usage", {})

        cpu_delta = (
            cpu_usage.get("total_usage", 0)
            - precpu_usage.get("total_usage", 0)
        )

        system_delta = (
            cpu_stats.get("system_cpu_usage", 0)
            - precpu_stats.get("system_cpu_usage", 0)
        )

        online_cpus = cpu_stats.get("online_cpus")

        if not online_cpus:
            online_cpus = len(
                cpu_usage.get("percpu_usage", [])
            )

        cpu_percent = 0.0

        if system_delta > 0 and cpu_delta >= 0:
            cpu_percent = (
                cpu_delta / system_delta
            ) * online_cpus * 100.0

        # -----------------------------
        # MEMORY METRICS
        # -----------------------------

        memory_stats = stats.get("memory_stats", {})

        memory_usage = memory_stats.get("usage", 0)
        memory_limit = memory_stats.get("limit", 0)

        # Docker uses different cache fields depending
        # on the underlying cgroup version.
        memory_details = memory_stats.get("stats", {})

        cache = memory_details.get(
            "inactive_file",
            memory_details.get("cache", 0)
        )

        memory_used = max(0, memory_usage - cache)

        memory_percent = 0.0

        if memory_limit > 0:
            memory_percent = (
                memory_used / memory_limit
            ) * 100.0

        # -----------------------------
        # NETWORK METRICS
        # -----------------------------

        networks = stats.get("networks", {})

        rx_bytes = sum(
            interface.get("rx_bytes", 0)
            for interface in networks.values()
        )

        tx_bytes = sum(
            interface.get("tx_bytes", 0)
            for interface in networks.values()
        )

        # -----------------------------
        # RESPONSE
        # -----------------------------

        return {
            "container_id": container.id,
            "name": container.name,
            "status": container.status,

            "cpu": {
                "usage_percent": round(cpu_percent, 2)
            },

            "memory": {
                "usage_bytes": memory_used,
                "raw_usage_bytes": memory_usage,
                "limit_bytes": memory_limit,
                "usage_percent": round(memory_percent, 2)
            },

            "network": {
                "rx_bytes": rx_bytes,
                "tx_bytes": tx_bytes
            }
        }

    except docker.errors.NotFound:
        raise HTTPException(
            status_code=404,
            detail="Container not found"
        )

    except docker.errors.APIError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Docker API error: {exc}"
        )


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

        # Only return environment variable names.
        # Never return actual environment values.
        env_names = [
            item.split("=", 1)[0]
            for item in config.get("Env", [])
        ]

        # Extract mount information.
        mounts = [
            {
                "type": mount.get("Type"),
                "destination": mount.get("Destination"),
                "rw": mount.get("RW", False)
            }
            for mount in data.get("Mounts", [])
        ]

        # Extract published host ports.
        port_bindings = host.get("PortBindings") or {}

        published_ports = []

        for container_port, bindings in port_bindings.items():
            for binding in bindings or []:
                published_ports.append({
                    "container_port": container_port,
                    "host_port": binding.get("HostPort"),
                    "host_ip": binding.get("HostIp", "")
                })

        return {
            "image": config.get("Image"),

            # Root execution
            "user": config.get("User", ""),

            # Privileged mode
            "privileged": host.get("Privileged", False),

            # Linux capabilities
            "cap_add": host.get("CapAdd") or [],
            "cap_drop": host.get("CapDrop") or [],

            # Host port exposure
            "published_ports": published_ports,

            # Environment variable names only
            "environment_variable_names": env_names,

            # Mounts
            "mounts": mounts,

            # Networking
            "network_mode": host.get("NetworkMode"),
            "networks": list(
                (data.get("NetworkSettings", {}).get("Networks") or {}).keys()
            ),

            # Additional security configuration
            "security_options": host.get("SecurityOpt") or [],
            "read_only_root_filesystem": config.get("ReadonlyRootfs", False),

            # Existing configuration
            "command": config.get("Cmd"),
            "entrypoint": config.get("Entrypoint"),
            "restart_policy": host.get("RestartPolicy"),
            "memory_limit_bytes": host.get("Memory"),
            "cpu_shares": host.get("CpuShares")
        }

    except docker.errors.NotFound:
        raise HTTPException(
            status_code=404,
            detail="Container not found"
        )

    except docker.errors.APIError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Docker API error: {exc}"
        )
