
from fastapi import FastAPI

from app.routes import containers, events, networks, admin
from app import metrics
app = FastAPI(
    title="Sentinel Docker Gateway",
    version="0.1.0"
)


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "docker-gateway"
    }


app.include_router(containers.router)
app.include_router(events.router)
app.include_router(networks.router)
app.include_router(admin.router)
app.include_router(metrics.router)
