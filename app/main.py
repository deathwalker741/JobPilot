"""FastAPI application entrypoint for JobPilot."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Dict

from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import logger, settings
from app.db import init_db
from app.web.routes import router as web_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize directories and database tables on startup."""
    settings.ensure_dirs()
    init_db()
    logger.info("JobPilot initialized (DB: %s)", settings.database_url)
    yield


app = FastAPI(
    title="JobPilot",
    description="Personal AI Job Search, Truthful Resume Tailoring, and Application Tracker",
    version="0.1.0",
    lifespan=lifespan,
)

settings.ensure_dirs()
app.mount("/generated", StaticFiles(directory=str(settings.generated_dir)), name="generated")
app.include_router(web_router)


@app.get("/health")
def health_check() -> Dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "service": "jobpilot"}


@app.get("/icon.svg")
def app_icon_svg() -> Response:
    """Vector app icon for PWA installation on mobile."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
        '<rect width="512" height="512" rx="112" fill="#09090b"/>'
        '<circle cx="256" cy="256" r="140" fill="#6366f1"/>'
        '<path d="M210 256l35 35 65-75" stroke="#ffffff" stroke-width="32" '
        'fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
        '</svg>'
    )
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/manifest.json")
def pwa_manifest() -> JSONResponse:
    """Progressive Web App manifest for iOS/Android home-screen installation."""
    manifest: Dict[str, Any] = {
        "name": "JobPilot Autonomous Tracker",
        "short_name": "JobPilot",
        "description": "Autonomous Job Search, Tailoring & Multi-Portal Application Control Center",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#09090b",
        "theme_color": "#09090b",
        "orientation": "portrait-primary",
        "icons": [
            {
                "src": "/icon.svg",
                "sizes": "any",
                "type": "image/svg+xml",
                "purpose": "any maskable",
            }
        ],
    }
    return JSONResponse(content=manifest)


@app.get("/sw.js")
def service_worker() -> Response:
    """Minimal Service Worker enabling Android/iOS standalone PWA install."""
    js = (
        "self.addEventListener('install', e => self.skipWaiting());\n"
        "self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));\n"
        "self.addEventListener('fetch', e => {});\n"
    )
    return Response(content=js, media_type="application/javascript")

