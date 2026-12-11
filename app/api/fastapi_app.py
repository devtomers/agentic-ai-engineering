"""FastAPI application factory."""

import asyncio
import hashlib
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app import config
from app.api.v1.agent_router import agent_router
from app.api.v1.ws_router import ws_router
from app.handlers.origin import same_origin
from app.mcp_server.http import create_mcp_route, mcp_enabled, mcp_lifespan
from app.telemetry import configure_telemetry

logger = structlog.get_logger(__name__)


async def _rag_startup_sync() -> None:
    """Bring documents placed in gs://<bucket>/rag/ into the RAG corpus (background)."""
    from app.context.rag.rag_engine_handler import rag_engine_handler

    try:
        result = await rag_engine_handler.sync_bucket()
        logger.info("RAG startup sync", result=result)
    except Exception:
        logger.warning("RAG startup sync failed", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan – startup / shutdown hooks."""
    logger.info("FastAPI application starting")
    sync_task = asyncio.create_task(_rag_startup_sync()) if config.RAG_AUTO_SYNC else None
    async with AsyncExitStack() as stack:
        if app.state.mcp_enabled:
            await stack.enter_async_context(mcp_lifespan())
        yield
    if sync_task and not sync_task.done():
        sync_task.cancel()
    logger.info("FastAPI application shutting down")


def create_app() -> FastAPI:
    """Factory that builds and returns the FastAPI application."""

    app = FastAPI(
        title="Agentic AI Engineering",
        description="Chat with AI agent teams via WebSocket.",
        version="0.1.0",
        lifespan=lifespan,
    )

    # ── OpenTelemetry → Cloud Trace (no-op locally unless OTEL_ENABLED=true) ─
    configure_telemetry(app)

    # ── Changes only from this app's own pages (no cross-site form posts) ──
    @app.middleware("http")
    async def refuse_cross_site_writes(request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and not same_origin(
            request.headers.get("origin"), request.headers.get("host")
        ):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        return await call_next(request)

    # ── Mount static assets (CSS, JS, images) ─────────────────────────────

    ui_dir = Path(__file__).resolve().parent.parent / "ui"
    app.mount("/static", StaticFiles(directory=str(ui_dir)), name="static")

    # ── Agent listing router (GET /api/v1/agents) ────────────────────────
    
    app.include_router(agent_router)

    # ── WebSocket chat router ──────────────────────────────────────────────

    app.include_router(ws_router)

    # ── MCP server (Streamable HTTP at /mcp) ───────────────────────────────

    app.state.mcp_enabled = mcp_enabled()
    if app.state.mcp_enabled:
        app.router.routes.append(create_mcp_route())

    # ── Serve the chat HTML page at / ──────────────────────────────────────

    def _versioned(asset: str) -> str:
        """``/static/<asset>?v=<content hash>`` – a new file gets a new URL (no stale cache)."""
        digest = hashlib.sha256((ui_dir / asset).read_bytes()).hexdigest()[:10]
        return f"/static/{asset}?v={digest}"

    @app.get("/", response_class=HTMLResponse)
    async def chat_page():
        """Serve the single-page chat interface (with cache-busted CSS / JS)."""
        html = (ui_dir / "chat.html").read_text(encoding="utf-8")
        for asset in ("css/chat.css", "js/chat.js"):
            html = html.replace(f'"/static/{asset}"', f'"{_versioned(asset)}"')
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    @app.get("/manual", response_class=HTMLResponse)
    async def manual_page():
        """User manual of the web app (all functions, linked from the header)."""
        html = (ui_dir / "manual.html").read_text(encoding="utf-8")
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    @app.get("/evals", response_class=HTMLResponse)
    async def evals_page():
        """🧪 Evals: run the ADK eval sets and chart the results (linked from the header)."""
        html = (ui_dir / "evals.html").read_text(encoding="utf-8")
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    # ── Health-check ───────────────────────────────────────────────────────

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        return Response(content=(ui_dir / "logo.svg").read_bytes(), media_type="image/svg+xml")

    return app
