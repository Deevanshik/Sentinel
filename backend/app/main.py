
from fastapi import FastAPI
from app.core.config import settings
from app.routes import metrics
from app.database.connection import init_database

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Agentic Infrastructure Monitoring Platform",
)

@app.on_event("startup")
async def startup_event():
    init_database()


@app.get("/")
async def root():
    return {
        "application": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "status": "running",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "backend",
    }

app.include_router(metrics.router)
