# Serve the built dashboard (app/dashboard/dist) from the API process; unknown non-API paths return index.html.

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

API_PREFIXES = ("api/", "api", "health", "docs", "redoc", "openapi.json")


def mount_dashboard(app: FastAPI, dist: Path) -> bool:
    # Add a catch-all route serving ``dist``. Call after every API route is defined.
    dist = Path(dist)
    index = dist / "index.html"
    if not index.is_file():
        return False
    root = dist.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def dashboard(full_path: str):
        if full_path.startswith(API_PREFIXES):
            raise HTTPException(status_code=404)
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)

    return True
