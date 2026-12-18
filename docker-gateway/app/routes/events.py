
import time

from fastapi import APIRouter, Query

from app.docker_client import client

router = APIRouter(prefix="/events", tags=["Docker Events"])


@router.get("")
def get_events(
    since_seconds: int = Query(default=3600, ge=1, le=86400),
    limit: int = Query(default=100, ge=1, le=500)
):
    now = int(time.time())

    events = client.events(
        since=now - since_seconds,
        until=now,
        decode=True,
        filters={"type": ["container"]}
    )

    results = []

    try:
        for event in events:
            results.append({
                "type": event.get("Type"),
                "action": event.get("Action"),
                "actor": event.get("Actor", {}),
                "time": event.get("time"),
                "time_nano": event.get("timeNano"),
            })

            if len(results) >= limit:
                break

    finally:
        events.close()

    return {"events": results, "count": len(results)}
