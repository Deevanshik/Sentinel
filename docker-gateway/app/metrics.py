
import time
import docker
from concurrent.futures import ThreadPoolExecutor, as_completed

from prometheus_client import Gauge, CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
from fastapi import APIRouter, Response

from app.docker_client import client

router = APIRouter()

def collect_container_metrics(container_id, name, image):
    docker_client = docker.DockerClient(
        base_url="unix:///var/run/docker.sock"
    )

    try:
        container = docker_client.containers.get(container_id)

        start_time = time.perf_counter()
        stats = container.stats(stream=False)
        duration = time.perf_counter() - start_time

        cpu_stats = stats["cpu_stats"]
        precpu_stats = stats["precpu_stats"]

        cpu_delta = (
            cpu_stats["cpu_usage"]["total_usage"]
            - precpu_stats["cpu_usage"]["total_usage"]
        )

        system_delta = (
            cpu_stats["system_cpu_usage"]
            - precpu_stats["system_cpu_usage"]
        )

        cpu_count = cpu_stats.get(
            "online_cpus",
            len(cpu_stats["cpu_usage"].get("percpu_usage", []))
        )

        cpu_percent = 0.0

        if system_delta > 0 and cpu_delta >= 0:
            cpu_percent = (
                cpu_delta / system_delta
            ) * cpu_count * 100

        memory_usage = stats["memory_stats"]["usage"]

        print(f"Stats collection for {name}: {duration:.2f}s")

        return container_id, name, image, cpu_percent, memory_usage

    except Exception as exc:
        print(f"Failed to collect metrics for {name}: {exc}")
        return None

    finally:
        docker_client.close()


@router.get("/metrics")
def get_metrics():

    registry = CollectorRegistry()

    container_cpu_usage = Gauge(
        "sentinel_container_cpu_usage_percent",
        "CPU usage percentage of a Docker container",
        ["container_id", "container_name", "image"],
        registry=registry
    )

    container_memory_usage = Gauge(
        "sentinel_container_memory_usage_bytes",
        "Memory usage in bytes of a Docker container",
        ["container_id", "container_name", "image"],
        registry=registry
    )

    containers = client.containers.list(all=False)

    container_data = []

    for container in containers:

        image = (
            (container.attrs.get("Config") or {}).get("Image")
            or container.attrs.get("Image")
            or "unknown"
        )

        container_data.append(
            (container.id, container.name, image)
        )

    max_workers = max(1, min(8, len(container_data)))

    with ThreadPoolExecutor(
        max_workers=max_workers
    ) as executor:

        futures = [
            executor.submit(
                collect_container_metrics, *data
            )
            for data in container_data
        ]

        for future in as_completed(futures):

            result = future.result()

            if result is None:
                continue

            (
                container_id,
                name,
                image,
                cpu_percent,
                memory_usage
            ) = result

            labels = (container_id, name, image)

            container_cpu_usage.labels(*labels).set(
                cpu_percent
            )

            container_memory_usage.labels(*labels).set(
                memory_usage
            )

    return Response(
        content=generate_latest(registry),
        media_type=CONTENT_TYPE_LATEST
    )