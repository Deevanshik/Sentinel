
from fastapi import APIRouter, Query

from app.services.prometheus_service import prometheus_service
from app.services.docker_gateway_service import (
    docker_gateway_service
)

from app.services.container_context_service import (
    get_container_context
)

from app.services.container_metrics_service import (
    get_historical_container_metrics
)

from app.services.telemetry_catalog_service import (
    refresh_telemetry_catalog,
    list_catalog_metrics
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
async def get_unified_container_metrics(
    container_id: str
):

    context = await get_container_context(container_id)

    details = context["details"]

    historical_metrics = await (
        get_historical_container_metrics(
            details["id"]
        )
    )

    return {
        "status": "success",

        "container": {
            "id": details["id"],
            "name": details["name"],
            "state": details["status"]
        },

        "current_metrics": context["live_metrics"],

        "historical_container_metrics": historical_metrics
    }

@router.get("/names")
async def list_metric_names():

    names = await prometheus_service.list_metrics()

    return {
        "count": len(names),
        "metrics": sorted(names)
    }


@router.get("/metadata/{metric_name}")
async def get_metric_metadata(metric_name: str):

    metadata = await (
        prometheus_service.get_metric_metadata(
            metric_name
        )
    )

    labels = await prometheus_service.get_metric_labels(
        metric_name
    )

    entries = metadata.get(metric_name, [])

    return {
        "metric_name": metric_name,
        "metadata_available": bool(entries),
        "metadata": entries,
        "labels": labels
    }

@router.post("/catalog/refresh")
async def refresh_catalog():

    return await refresh_telemetry_catalog()


@router.get("/catalog")
def get_catalog(prefix: str = ""):

    metrics = list_catalog_metrics(prefix)

    return {
        "count": len(metrics),
        "metrics": metrics
    }