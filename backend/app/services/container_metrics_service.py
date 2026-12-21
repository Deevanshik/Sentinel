import json
import math
import time

from fastapi import HTTPException

from app.services.prometheus_service import (
    prometheus_service
)


CONTAINER_METRICS = {
    "cpu": "sentinel_container_cpu_usage_percent",
    "memory": "sentinel_container_memory_usage_bytes"
}

HISTORY_WINDOW = "1h"
STALE_AFTER_SECONDS = 30


def summarize_samples(series):

    samples = [
        (float(timestamp), float(value))
        for item in series
        for timestamp, value in item.get("values", [])
        if math.isfinite(float(value))
    ]

    if not samples:

        return {
            "available": False,
            "status": "missing",
            "sample_count": 0,
            "last_sample_at": None
        }

    last_timestamp = max(
        timestamp for timestamp, _ in samples
    )

    age_seconds = max(0, time.time() - last_timestamp)

    return {
        "available": True,
        "status": (
            "stale"
            if age_seconds > STALE_AFTER_SECONDS
            else "available"
        ),
        "sample_count": len(samples),
        "last_sample_at": last_timestamp,
        "age_seconds": round(age_seconds, 2)
    }


async def get_historical_container_metrics(
    container_id: str
):

    metrics = {}

    for signal, metric_name in CONTAINER_METRICS.items():

        selector = (
            metric_name
            + '{job="docker-gateway",container_id='
            + json.dumps(container_id)
            + "}"
        )

        query = f"{selector}[{HISTORY_WINDOW}]"

        try:

            data = await prometheus_service.query(query)

            summary = summarize_samples(
                data["result"]
            )

        except HTTPException as exc:

            summary = {
                "available": False,
                "status": "unknown",
                "reason": exc.detail
            }

        metrics[signal] = {
            "metric_name": metric_name,
            "selector": selector,
            **summary
        }

    return {
        "source": "prometheus",
        "lookback": HISTORY_WINDOW,
        "available": any(
            metric["available"]
            for metric in metrics.values()
        ),
        "metrics": metrics
    }