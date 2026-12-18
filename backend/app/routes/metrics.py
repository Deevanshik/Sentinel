
from fastapi import APIRouter, Query

from app.services.prometheus_service import prometheus_service
from app.services.docker_gateway_service import (
    docker_gateway_service
)

router = APIRouter(
    prefix="/metrics",
    tags=["Metrics"]
)


@router.get("/query")
async def query_metrics(
    query: str = Query(..., min_length=1, max_length=2000)
):
    """
    Retrieve current metrics using PromQL.
    """

    data = await prometheus_service.query(query)

    return {
        "status": "success",
        "data": data
    }


@router.get("/query-range")
async def query_metrics_range(
    query: str = Query(..., min_length=1, max_length=2000),
    start: str = Query(...),
    end: str = Query(...),
    step: str = Query(default="15s")
):
    """
    Retrieve historical metrics over a time range.
    """

    data = await prometheus_service.query_range(
        promql=query,
        start=start,
        end=end,
        step=step
    )

    return {
        "status": "success",
        "data": data
    }


@router.get("/containers/{container_id}")
async def get_unified_container_metrics(container_id: str):
    """
    Retrieve current container metrics and,
    where applicable, application metrics.
    """

    # 1. Retrieve live Docker statistics.
    container_stats = (
        await docker_gateway_service.get_container_stats(
            container_id
        )
    )

    # 2. Historical per-container metrics are currently
    # unavailable because cAdvisor identity mapping
    # isn't reliable on our Docker Desktop setup.
    historical_metrics = {
        "available": False,
        "reason": (
            "cAdvisor does not currently expose reliable "
            "individual Docker container identities."
        )
    }

    # 3. Retrieve application metrics only for our
    # instrumented sample application.
    application_metrics = None

    if container_stats["name"] == "sentinel-sample-app":

        requests = await prometheus_service.query(
            "app_requests_total"
        )

        active_requests = await prometheus_service.query(
            "app_active_requests"
        )

        dependency = await prometheus_service.query(
            "app_dependency_up"
        )

        application_metrics = {
            "requests_total": requests,
            "active_requests": active_requests,
            "dependency_status": dependency
        }

    # 4. Return a unified response.
    return {
        "status": "success",
        "container": {
            "id": container_stats["container_id"],
            "name": container_stats["name"],
            "state": container_stats["status"]
        },
        "current_metrics": {
            "source": "docker-gateway",
            "cpu": container_stats["cpu"],
            "memory": container_stats["memory"],
            "network": container_stats["network"]
        },
        "application_metrics": {
            "source": "prometheus",
            "data": application_metrics
        },
        "historical_container_metrics": historical_metrics
    }
