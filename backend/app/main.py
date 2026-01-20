"""FastAPI application entrypoint."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.v1 import buyer, listings, seller
from .core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Offer Strength Analyzer API surface.",
)

app.include_router(buyer.router, prefix="/api/v1")
app.include_router(seller.router, prefix="/api/v1")
app.include_router(listings.router, prefix="/api/v1")

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "static"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic liveliness probe."""
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def landing() -> FileResponse:
    """Serve the React-based landing page when available."""
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Frontend not built.")
    return FileResponse(index_file)
