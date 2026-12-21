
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