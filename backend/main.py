"""TrafficSense AI backend entry point.

Run from backend/:  uvicorn main:app --reload
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import accident, ai, congestion, datasets, eda, history, prediction, reports, risk, settings_api
from app.core.config import settings
from app.core.db import SessionLocal, init_db
from app.services.dataset_service import DatasetError, ingest_sample


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        from app.models import Dataset

        if db.query(Dataset).count() == 0:
            try:
                ingest_sample(db)  # bundled synthetic sample, clearly labelled as sample data
            except DatasetError:
                pass
    finally:
        db.close()
    yield


app = FastAPI(
    title="TrafficSense AI API",
    description="Intelligent Traffic Prediction & Smart City Analytics Platform — FastAPI backend.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (datasets, eda, prediction, congestion, accident, risk, ai, reports, history, settings_api):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "TrafficSense AI", "version": "1.0.0"}


# Static assets belong to the application image, even when ROOT_DIR points to
# a mounted volume for SQLite and generated files.
FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_frontend(full_path: str):
        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        index = FRONTEND_DIST / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Frontend build not found")
else:

    @app.get("/")
    def root():
        return {
            "name": "TrafficSense AI API",
            "docs": "/docs",
            "health": "/api/health",
            "note": "Frontend not built yet — run `npm install && npm run build` in frontend/ or use `npm run dev` on port 5173.",
        }
