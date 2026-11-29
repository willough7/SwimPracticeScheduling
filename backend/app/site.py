"""The whole website from one server, for production: the API under /api,
and the built React frontend for everything else.

In development, Vite serves the frontend and forwards /api/... to the API
(see frontend/vite.config.ts). In production there's no Vite: `npm run build`
turns the frontend into plain files in frontend/dist, and this serves them.

Serving both from one address keeps things simple: the frontend's "/api/..."
requests work unchanged, there's no CORS to set up, and the browser sends the
admin login cookie (SameSite=Strict, so same-site requests only) as usual.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.main import app as api

# backend/app/site.py -> the repo root -> frontend/dist
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_site(frontend_dist: Path = FRONTEND_DIST) -> FastAPI:
    if (not (frontend_dist / "index.html").exists()):
        raise RuntimeError(f"There's no built frontend in {frontend_dist}. "
                           "Run `npm run build` in the frontend folder first.")

    # The outer app only routes requests; the API's own docs stay at /api/docs
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    # Mounts are checked in order, so anything starting with /api goes to the
    # API (which sees the path without the /api, just like Vite's rewrite)...
    site.mount("/api", api)
    # ...and everything else is a frontend file. html=True serves index.html for "/".
    site.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
    return site
