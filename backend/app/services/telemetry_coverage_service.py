from fastapi import HTTPException

from app.services.container_context_service import (
    get_container_context
)

from app.services.container_metrics_service import (
    get_historical_container_metrics,
    summarize_samples,
    HISTORY_WINDOW
)

from app.services.telemetry_catalog_service import (
    list_catalog_metrics
)

from app.services.docker_gateway_service import (
    docker_gateway_service
)

from app.services.prometheus_service import (
    prometheus_service
)


APPLICATION_JOB_MAPPING = {
    "sentinel-sample-app": "sample-app"
}

async def get_application_telemetry(container_name):

    job = APPLICATION_JOB_MAPPING.get(container_name)

    if job is None:

        return {
            "status": "missing",
            "reason": "No application scrape job mapped",
            "metrics": []
        }

    query = (
        f'{{job="{job}",__name__=~"app_.+"}}'
        f"[{HISTORY_WINDOW}]"
    )

    try:

        data = await prometheus_service.query(query)

    except HTTPException as exc:

        return {
            "status": "unknown",
            "reason": exc.detail,
            "metrics": []
        }

    grouped_series = {}

    for series in data["result"]:

        metric_name = series.get(
            "metric", {}
        ).get("__name__")

        if metric_name:

            grouped_series.setdefault(
                metric_name, []
            ).append(series)

    metrics = []

    for metric_name, series in sorted(
        grouped_series.items()
    ):

        metrics.append({
            "metric_name": metric_name,
            **summarize_samples(series)
        })

    if any(
        metric["status"] == "available"
        for metric in metrics
    ):
        status = "available"

    elif any(
        metric["status"] == "stale"
        for metric in metrics
    ):
        status = "stale"

    else:
        status = "missing"

    return {
        "status": status,
        "job": job,
        "scope": "application_service",
        "metrics": metrics
    }

async def get_logs_coverage(container_id):

    try:

        result = await (
            docker_gateway_service.get_container_logs(
                container_id,
                tail=1
            )
        )

        has_logs = bool(
            result.get("logs", "").strip()
        )

        return {
            "status": (
                "available"
                if has_logs
                else "missing"
            ),
            "source": "docker-gateway",
            "accessible": True,
            "reason": (
                None
                if has_logs
                else "No log entries returned"
            )
        }

    except HTTPException as exc:

        return {
            "status": "unknown",
            "source": "docker-gateway",
            "accessible": False,
            "reason": exc.detail
        }

async def get_telemetry_coverage(container_id: str):

    context = await get_container_context(container_id)

    details = context["details"]
    live_metrics = context["live_metrics"]

    container_id = details["id"]

    historical = await (
        get_historical_container_metrics(
            container_id
        )
    )

    application = await get_application_telemetry(
        details["name"]
    )

    logs = await get_logs_coverage(container_id)

    state = details.get("state", {})

    if live_metrics["available"]:
        live_status = "available"

    elif details["status"] != "running":
        live_status = "missing"

    else:
        live_status = "unknown"

    restart_oom_available = (
        "restart_count" in details
        and "OOMKilled" in state
    )

    coverage = {

        "docker_metadata": {
            "status": "available",
            "source": "docker-gateway"
        },

        "runtime_state": {
            "status": "available",
            "state": details["status"]
        },

        "live_metrics": {
            "status": live_status,
            "reason": live_metrics["reason"]
        },

        "historical_cpu": historical["metrics"]["cpu"],

        "historical_memory": (
            historical["metrics"]["memory"]
        ),

        "restart_oom": {
            "status": (
                "available"
                if restart_oom_available
                else "unknown"
            ),
            "restart_count": details.get("restart_count"),
            "oom_killed": state.get("OOMKilled"),
            "exit_code": details.get("exit_code")
        },

        "docker_logs": logs,

        "application_metrics": application
    }

    catalog_entries = {
        metric["metric_name"]: metric
        for metric in list_catalog_metrics()
    }

    relevant_metrics = set()

    for metric in historical["metrics"].values():

        if metric["available"]:
            relevant_metrics.add(
                metric["metric_name"]
            )

    for metric in application["metrics"]:

        if metric["available"]:
            relevant_metrics.add(
                metric["metric_name"]
            )

    resource_telemetry = []

    for name in sorted(relevant_metrics):

        entry = catalog_entries.get(name)

        resource_telemetry.append({
            "metric_name": name,
            "cataloged": entry is not None,
            "metadata": (
                {
                    "metric_type": entry["metric_type"],
                    "help_text": entry["help_text"],
                    "labels": entry["labels"]
                }
                if entry
                else None
            )
        })

    return {
        "container": {
            "id": container_id,
            "name": details["name"],
            "state": details["status"]
        },

        "lookback": HISTORY_WINDOW,

        "coverage": coverage,

        "resource_telemetry": resource_telemetry,

        "missing_signals": [
            name
            for name, signal in coverage.items()
            if signal["status"] == "missing"
        ],

        "stale_signals": [
            name
            for name, signal in coverage.items()
            if signal["status"] == "stale"
        ],

        "unknown_signals": [
            name
            for name, signal in coverage.items()
            if signal["status"] == "unknown"
        ]
    }