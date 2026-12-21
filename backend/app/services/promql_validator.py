import math
import re

from datetime import datetime

from fastapi import HTTPException

from app.core.config import settings


def validate_promql(promql: str):

    promql = promql.strip()

    if not promql:

        raise HTTPException(
            status_code=422,
            detail="PromQL query cannot be empty"
        )

    if len(promql) > settings.PROMQL_MAX_QUERY_LENGTH:

        raise HTTPException(
            status_code=422,
            detail="PromQL query exceeds maximum length"
        )

    return promql


def parse_timestamp(value: str) -> float:

    try:

        timestamp = float(value)

    except ValueError:

        try:

            dt = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            if dt.tzinfo is None:
                raise ValueError

            timestamp = dt.timestamp()

        except (ValueError, OverflowError, OSError):

            raise HTTPException(
                status_code=422,
                detail="Invalid timestamp or missing timezone"
            )

    if not math.isfinite(timestamp):

        raise HTTPException(
            status_code=422,
            detail="Timestamp must be finite"
        )

    return timestamp


def parse_step(step: str) -> int:

    match = re.fullmatch(
        r"([0-9]{1,9})([smh]?)",
        step.strip()
    )

    if not match:

        raise HTTPException(
            status_code=422,
            detail="Invalid step. Use 5s, 30s, 1m or 1h"
        )

    value = int(match.group(1))
    unit = match.group(2)

    multipliers = {
        "": 1,
        "s": 1,
        "m": 60,
        "h": 3600
    }

    return value * multipliers[unit]


def validate_range_query(
    promql: str,
    start: str,
    end: str,
    step: str
):

    promql = validate_promql(promql)

    start_seconds = parse_timestamp(start)

    end_seconds = parse_timestamp(end)

    step_seconds = parse_step(step)

    if end_seconds <= start_seconds:

        raise HTTPException(
            status_code=422,
            detail="End time must be greater than start time"
        )

    duration = end_seconds - start_seconds

    if duration > settings.PROMQL_MAX_RANGE_SECONDS:

        raise HTTPException(
            status_code=422,
            detail="Query exceeds maximum allowed time range"
        )

    if step_seconds < settings.PROMQL_MIN_STEP_SECONDS:

        raise HTTPException(
            status_code=422,
            detail="Query step is too small"
        )

    points = math.floor(duration / step_seconds) + 1

    if points > settings.PROMQL_MAX_POINTS:

        raise HTTPException(
            status_code=422,
            detail="Query exceeds maximum evaluation points"
        )

    return {
        "query": promql,
        "start": start_seconds,
        "end": end_seconds,
        "step": step_seconds
    }