
import asyncio
import logging

from fastapi import FastAPI

from app.core.config import settings
from app.routes import metrics
from app.routes import incidents

from app.database.connection import init_database

from app.services.incident_ingestion import (
    incident_ingestion_service
)

from app.routes import security
from app.routes import connections
from app.routes import resources
from app.routes import investigations
from app.routes import jobs


logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Agentic Infrastructure Monitoring Platform"
)


ingestion_task = None


@app.on_event("startup")
async def startup_event():

    global ingestion_task

    init_database()

    ingestion_task = asyncio.create_task(
        incident_ingestion_service.run()
    )


@app.on_event("shutdown")
async def shutdown_event():

    incident_ingestion_service.stop()

    if ingestion_task:

        ingestion_task.cancel()

        try:
            await ingestion_task

        except asyncio.CancelledError:
            pass


@app.get("/")
async def root():

    return {
        "application": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "status": "running"
    }


@app.get("/health")
async def health():

    return {
        "status": "healthy",
        "service": "backend"
    }


app.include_router(metrics.router)

app.include_router(incidents.router)

app.include_router(security.router)

app.include_router(connections.router)

app.include_router(resources.router)

app.include_router(investigations.router)

app.include_router(jobs.router)