import time
import os
import asyncio

from fastapi import FastAPI, HTTPException
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from fastapi.responses import Response

app = FastAPI(title="Sentinel Sample Application")

# Total HTTP requests
REQUEST_COUNT = Counter(
    "app_requests_total",
    "Total number of application requests",
    ["endpoint", "method", "status"]
)

# Request processing duration
REQUEST_LATENCY = Histogram(
    "app_request_duration_seconds",
    "Request processing duration",
    ["endpoint"]
)

# Current active requests
ACTIVE_REQUESTS = Gauge(
    "app_active_requests",
    "Number of active requests"
)

# Dependency availability
DEPENDENCY_UP = Gauge(
    "app_dependency_up",
    "Whether the simulated dependency is available"
)

dependency_available = True


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/metrics")
async def metrics():
    return Response(
        generate_latest(),
        media_type="text/plain"
    )


@app.get("/api/request")
async def normal_request():
    start = time.time()
    ACTIVE_REQUESTS.inc()

    try:
        await asyncio.sleep(0.1)

        REQUEST_COUNT.labels(
            endpoint="/api/request",
            method="GET",
            status="200"
        ).inc()

        return {"message": "Request successful"}

    finally:
        REQUEST_LATENCY.labels(
            endpoint="/api/request"
        ).observe(time.time() - start)

        ACTIVE_REQUESTS.dec()


@app.get("/api/error")
async def error_request():
    REQUEST_COUNT.labels(
        endpoint="/api/error",
        method="GET",
        status="500"
    ).inc()

    raise HTTPException(
        status_code=500,
        detail="Simulated internal server error"
    )


@app.get("/api/dependency")
async def dependency_request():
    if not dependency_available:
        DEPENDENCY_UP.set(0)

        raise HTTPException(
            status_code=503,
            detail="Simulated dependency unavailable"
        )

    DEPENDENCY_UP.set(1)
    return {"message": "Dependency working"}


@app.get("/fault/cpu")
async def cpu_fault():
    duration = 5
    end = time.time() + duration

    while time.time() < end:
        _ = sum(i * i for i in range(10000))

    return {"message": "CPU stress completed"}


@app.get("/fault/memory")
async def memory_fault():
    # Allocate memory in a controlled manner.
    # We will configure Docker memory limits later.
    size_mb = 50
    data = bytearray(size_mb * 1024 * 1024)

    return {
        "message": "Memory allocation completed",
        "allocated_mb": size_mb
    }

@app.post("/fault/dependency/{state}")
async def set_dependency(state: str):
    global dependency_available

    if state not in ("up", "down"):
        raise HTTPException(
            status_code=400,
            detail="State must be 'up' or 'down'"
        )

    dependency_available = state == "up"
    DEPENDENCY_UP.set(1 if dependency_available else 0)

    return {
        "dependency_available": dependency_available
    }