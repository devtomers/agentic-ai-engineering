"""Agent listing API – v1."""

import asyncio
import base64
import re
import time
from urllib.parse import quote

import httpx
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app import config
from app.agent_repo import get_agent, list_agents
from app.agent_repo.external import EXTERNAL_AGENTS
from app.agent_repo.team_controls import default_settings
from app.agent_repo.team_structure import topology
from app.context.artifacts.artifact_service_handler import artifact_service_handler
from app.context.memory.memory_bank_handler import memory_bank_handler
from app.context.okf import get_bundle
from app.context.okf.okf_editor import (
    accept_proposal, curator_writes_today, list_proposals, reject_proposal, remove_concept, verify_concept)
from app.context.rag.rag_engine_handler import RAG_PREFIX, rag_engine_handler
from app.handlers.agent_team_app import app_name_for
from app.handlers.agent_team_handler import TITLE_KEY
from app.handlers.inspector import session_snapshot
from app.handlers.session_handler import session_handler

agent_router = APIRouter(prefix="/api/v1", tags=["agents"])


@agent_router.get("/agents")
async def get_agents() -> dict:
    """Return all registered agents, the default agent and the team control defaults."""
    return {
        "agents": list_agents(),
        "default": config.DEFAULT_AGENT_ID,
        "team_defaults": default_settings(),
    }


# ── Topology: the real agent tree ────────────────────────────────────────


@agent_router.get("/topology")
async def get_topology(agent_id: str = Query(..., description="Agent ID")) -> dict:
    """The full ADK agent tree of one registered agent or team (read from the live objects)."""
    try:
        root = get_agent(agent_id)
    except KeyError:
        return {"error": f"Unknown agent: {agent_id}"}
    return {"agent_id": agent_id, "root": topology(root)}


# ── External agents (A2A) ────────────────────────────────────────────────

_CARD_CACHE: dict[str, tuple[float, dict]] = {}
_CARD_TTL = 600  # seconds


async def _fetch_card(url: str) -> dict:
    """Fetch an agent card (cached for 10 minutes)."""
    cached = _CARD_CACHE.get(url)
    if cached and time.time() - cached[0] < _CARD_TTL:
        return cached[1]
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            response = await client.get(url, headers={"Accept": "application/json"})
            response.raise_for_status()
            result = {"online": True, "card": response.json(), "error": None}
    except Exception as e:
        result = {"online": False, "card": None, "error": str(e)[:200]}
    _CARD_CACHE[url] = (time.time(), result)
    return result


@agent_router.get("/external-agents")
async def get_external_agents() -> dict:
    """The external A2A agents this app can call, with their live agent card."""
    agents = []
    for agent_id, meta in EXTERNAL_AGENTS.items():
        agents.append({
            "id": agent_id,
            "label": meta["label"],
            "provider": meta["provider"],
            "card_url": meta["card_url"],
            "note": meta["note"],
            **await _fetch_card(meta["card_url"]),
        })
    return {"agents": agents}


# ── Sessions (the UI's tabs) ─────────────────────────────────────────────


@agent_router.get("/sessions")
async def get_sessions() -> dict:
    """All conversations of the browser user, newest first, across all agents (each once)."""
    agent_of = {}
    for agent in list_agents():
        agent_of.setdefault(app_name_for(agent["id"]), agent["id"])
    sessions = [
        {
            "agent_id": agent_of[app],
            "session_id": s.id,
            "title": (s.state or {}).get(TITLE_KEY, ""),
            "last_update_time": s.last_update_time,
        }
        for app, s in await session_handler.list_all_sessions(list(agent_of))
        if app in agent_of
    ]
    sessions.sort(key=lambda s: s["last_update_time"] or 0, reverse=True)
    return {"sessions": sessions}


@agent_router.delete("/sessions")
async def delete_session(
    agent_id: str = Query(..., description="Agent ID"),
    session_id: str = Query(..., description="Session ID"),
) -> dict:
    """Delete one conversation for good."""
    try:
        await session_handler.delete_session(app_name_for(agent_id), session_id)
        return {"status": "ok"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@agent_router.get("/inspect")
async def inspect_session(
    agent_id: str = Query(..., description="Agent ID"),
    session_id: str = Query(..., description="Session ID"),
) -> dict:
    """Events, state and metadata of one session – for the UI's Inspector."""
    try:
        app_name = app_name_for(agent_id)
    except KeyError:
        return {"error": f"Unknown agent: {agent_id}"}
    session = await session_handler.get_session(app_name, session_id)
    if session is None:
        return {"error": "Session not found"}
    try:
        artifacts = await artifact_service_handler.service.list_artifact_keys(
            app_name=app_name, user_id=config.USER_ID, session_id=session_id
        )
    except Exception:
        artifacts = []
    return session_snapshot(session, agent_id, artifacts)


# ── Artifacts ────────────────────────────────────────────────────────────


_SESSION_ID = re.compile(r"[\w.-]{1,200}")


def _app_or_404(agent_id: str, session_id: str | None = None) -> str:
    """The ADK app name of *agent_id* – 404 for an unknown agent, 400 for a malformed session id."""
    try:
        app_name = app_name_for(agent_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown agent: {agent_id}") from None
    if session_id is not None and not _SESSION_ID.fullmatch(session_id):
        raise HTTPException(status_code=400, detail="Invalid session id")
    return app_name


@agent_router.get("/artifacts")
async def get_artifacts(
    agent_id: str = Query(..., description="Agent ID"),
    session_id: str = Query(..., description="Session ID"),
) -> dict:
    """Return all artifact filenames of one session."""
    keys = await artifact_service_handler.service.list_artifact_keys(
        app_name=_app_or_404(agent_id, session_id),
        user_id=config.USER_ID,
        session_id=session_id,
    )
    return {"artifacts": keys}


def _list_all_artifacts(prefixes: dict[tuple[str, str], str]) -> list[dict]:
    """Every artifact file (newest version) under the given ``{app}/{user}/`` prefixes.

    Blob names: ``{app}/{user}/{session_id}/{filename}/{version}``
    (user-scoped files: ``{app}/{user}/user/{filename}/{version}``).
    """
    bucket = artifact_service_handler.service.bucket
    files: dict[tuple, dict] = {}
    for (agent_id, user_id), prefix in prefixes.items():
        for blob in bucket.list_blobs(prefix=prefix):
            parts = blob.name[len(prefix):].split("/")
            if len(parts) < 3 or not parts[-1].isdigit():
                continue
            session_id, filename, version = parts[0], "/".join(parts[1:-1]), int(parts[-1])
            key = (agent_id, user_id, session_id, filename)
            found = files.get(key)
            if found is None or version > found["version"]:
                files[key] = {
                    "agent_id": agent_id,
                    "user": "mcp" if user_id == config.MCP_USER_ID else "browser",
                    "session_id": session_id,
                    "filename": filename,
                    "version": version,
                    "versions": (found["versions"] if found else 0),
                    "size": blob.size,
                    "updated": blob.updated.timestamp() if blob.updated else None,
                }
            files[key]["versions"] += 1
    return sorted(files.values(), key=lambda f: f["updated"] or 0, reverse=True)


@agent_router.get("/artifacts/all")
async def get_all_artifacts() -> dict:
    """All artifacts of the browser user, newest first, across all agents and conversations.

    Read directly from the bucket (no LLM). ``title`` / ``exists`` come from the session
    service: conversations of another environment (local SQLite vs. Cloud Run) share the
    bucket, but not the sessions – those have no title and cannot be opened here.
    """
    # The browser user's files, plus files added through the MCP server (its own user id).
    prefixes = {
        (a["id"], user): f"{app_name_for(a['id'])}/{user}/"
        for a in list_agents() for user in (config.USER_ID, config.MCP_USER_ID)
    }
    files = await asyncio.to_thread(_list_all_artifacts, prefixes)
    titles: dict[tuple, str] = {}
    for s in (await get_sessions())["sessions"]:
        titles[(s["agent_id"], s["session_id"])] = s["title"] or ""
    for f in files:
        key = (f["agent_id"], f["session_id"])
        f["exists"] = f["user"] == "browser" and key in titles
        f["title"] = titles.get(key, "")
        # Where is the conversation? Agent Runtime (Cloud Run) session ids are numbers,
        # SQLite (local) ids are UUIDs.
        cloud_id = f["session_id"].isdigit()
        here_is_cloud = config.SESSION_BACKEND == "VERTEX"
        f["chat"] = ("mcp" if f["user"] == "mcp" else "here" if f["exists"]
                     else "cloud" if cloud_id and not here_is_cloud
                     else "local" if not cloud_id and here_is_cloud else "deleted")
    return {"artifacts": files}


def _attachment(filename: str) -> str:
    """Content-Disposition that also works for non-ASCII names (RFC 6266 / 5987)."""
    ascii_name = filename.encode("ascii", "replace").decode().replace("?", "_").replace('"', "")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


@agent_router.get("/artifacts/download")
async def download_artifact(
    agent_id: str = Query(..., description="Agent ID"),
    session_id: str = Query(..., description="Session ID"),
    filename: str = Query(..., description="Artifact filename"),
    user: str = Query("browser", description="'browser' or 'mcp' (files added via the MCP server)"),
) -> Response:
    """Download a single artifact by filename."""
    part = await artifact_service_handler.service.load_artifact(
        app_name=_app_or_404(agent_id, session_id),
        user_id=config.MCP_USER_ID if user == "mcp" else config.USER_ID,
        session_id=session_id,
        filename=filename,
    )
    if part is None:
        return Response(content="Artifact not found", status_code=404)

    if part.text is not None:  # an empty text file is still a file
        data = part.text.encode("utf-8")
        mime = "text/plain"
    elif part.inline_data:
        data = part.inline_data.data
        mime = part.inline_data.mime_type or "application/octet-stream"
    else:
        return Response(content="Artifact has no content", status_code=404)

    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": _attachment(filename)},
    )


@agent_router.get("/memories")
async def get_memories(
    agent_id: str = Query(..., description="Agent ID"),
    query: str = Query("*", description="Search query for memory facts"),
) -> dict:
    """Return memory facts for the given agent's user scope."""
    app_name = _app_or_404(agent_id)
    if memory_bank_handler.service is None:
        return {"memories": [], "error": "Memory bank not available"}
    try:
        result = await memory_bank_handler.service.search_memory(
            app_name=app_name,
            user_id=config.USER_ID,
            query=query,
        )
        facts = [
            {
                "text": entry.content.parts[0].text if entry.content and entry.content.parts else "",
                "timestamp": entry.timestamp or "",
            }
            for entry in (result.memories or [])
        ]
        return {"memories": facts}
    except Exception as e:
        return {"memories": [], "error": str(e)}


# ── OKF knowledge base ──────────────────────────────────────────────────


@agent_router.get("/okf")
async def get_okf() -> dict:
    """The OKF bundle: metadata, directories, every concept (short form, trust, links), the
    knowledge curator's pending suggestions and its settings."""
    graph = await asyncio.to_thread(lambda: get_bundle().graph())  # may read the bucket
    graph["proposals"] = await asyncio.to_thread(list_proposals)
    graph["curator"] = {"default_mode": config.OKF_CURATOR_MODE, "max_per_day": config.OKF_CURATOR_MAX_PER_DAY,
                        "today": await asyncio.to_thread(curator_writes_today)}
    return graph


@agent_router.get("/okf/concept")
async def get_okf_concept(id: str = Query(..., description="Concept id, e.g. concepts/rag")) -> dict:
    """One OKF concept with body, sources, trust, links and backlinks."""
    bundle = await asyncio.to_thread(get_bundle)
    concept = bundle.find(id)
    if concept is None:
        return {"error": f"No concept '{id}'"}
    return bundle.detail(concept)


@agent_router.post("/okf/verify")
async def verify_okf_concept(id: str = Query(..., description="Concept id")) -> dict:
    """Mark a concept as checked by you (trust: human-reviewed). Stored in the learned layer."""
    return await asyncio.to_thread(verify_concept, id)


@agent_router.post("/okf/proposals/accept")
async def accept_okf_proposal(id: str = Query(..., description="Concept id of the suggestion")) -> dict:
    """Accept a suggestion of the knowledge curator: it becomes a (still unverified) concept."""
    return await asyncio.to_thread(accept_proposal, id)


@agent_router.delete("/okf/proposals")
async def reject_okf_proposal(id: str = Query(..., description="Concept id of the suggestion")) -> dict:
    """Reject (discard) a suggestion of the knowledge curator."""
    return await asyncio.to_thread(reject_proposal, id)


@agent_router.delete("/okf/concept")
async def delete_okf_concept(id: str = Query(..., description="Concept id")) -> dict:
    """Remove a learned concept, revert a changed one to its original, or withdraw a review."""
    return await asyncio.to_thread(remove_concept, id)


# ── Evaluation (🧪 Evals page) ─────────────────────────────────────────


class EvalRunRequest(BaseModel):
    agent: str
    eval_set_id: str
    case_ids: list[str] | None = None
    metrics: list[dict] | None = None   # [{"name": ..., "threshold": ...}]; default: test_config.json
    num_runs: int = 1


@agent_router.get("/evals")
async def get_evals() -> dict:
    """Eval sets (evals/<agent>/*.evalset.json) with their cases, and the metrics the page offers."""
    from app.evaluation import eval_runner

    try:
        sets = await asyncio.to_thread(eval_runner.list_eval_sets)
    except Exception as e:
        return {"sets": [], "metrics": eval_runner.METRICS, "error": str(e)}
    return {"sets": sets, "metrics": eval_runner.METRICS, "judge_model": config.EVAL_JUDGE_MODEL,
            "store": eval_runner.get_results_store().describe()}


@agent_router.post("/evals/run")
async def post_eval_run(req: EvalRunRequest) -> dict:
    """Run an eval set with ADK's LocalEvalService (inference + scoring) and store the result."""
    from app.evaluation import eval_runner

    try:
        return await eval_runner.run_eval(req.agent, req.eval_set_id, case_ids=req.case_ids,
                                          metrics=req.metrics, num_runs=req.num_runs)
    except ModuleNotFoundError as e:
        return {"status": "error", "errors": [f"Eval dependencies missing ({e}) – install google-adk[eval]."]}
    except Exception as e:
        return {"status": "error", "errors": [str(e)]}


@agent_router.get("/evals/history")
async def get_eval_history(agent: str, eval_set_id: str) -> dict:
    """All stored runs of one eval set (oldest first)."""
    from app.evaluation import eval_runner

    try:
        return {"runs": await asyncio.to_thread(eval_runner.history, agent, eval_set_id)}
    except Exception as e:
        return {"runs": [], "error": str(e)}


@agent_router.delete("/evals/history")
async def delete_eval_run(agent: str, eval_set_id: str, run_id: str) -> dict:
    """Delete one stored run."""
    from app.evaluation import eval_runner

    try:
        return {"deleted": await asyncio.to_thread(eval_runner.delete_run, agent, eval_set_id, run_id)}
    except Exception as e:
        return {"deleted": False, "error": str(e)}


# ── RAG corpus management ───────────────────────────────────────────────


@agent_router.get("/rag/files")
async def get_rag_files() -> dict:
    """List all files in the RAG corpus (and the bucket folder that is synced into it)."""
    folder = f"gs://{config.GOOGLE_CLOUD_STORAGE_BUCKET}/{RAG_PREFIX}"
    if not rag_engine_handler.available:
        return {"files": [], "folder": folder, "error": "RAG engine not available"}
    return {"files": await rag_engine_handler.list_files(), "folder": folder}


class RagUploadFile(BaseModel):
    name: str
    data: str  # base64


class RagUploadRequest(BaseModel):
    files: list[RagUploadFile]


@agent_router.post("/rag/upload")
async def upload_rag_files(body: RagUploadRequest) -> dict:
    """Add documents: stored in gs://<bucket>/rag/ and uploaded straight into the corpus."""
    results = []
    for f in body.files:
        try:
            data = base64.b64decode(f.data)
        except Exception:
            results.append({"name": f.name, "status": "error", "message": "Invalid file data"})
            continue
        results.append(await rag_engine_handler.add_document(f.name, data))
    added = sum(r["status"] == "added" for r in results)
    return {"status": "ok" if added or all(r["status"] == "exists" for r in results) else "error",
            "added": added, "results": results}


@agent_router.post("/rag/sync")
async def sync_rag_bucket() -> dict:
    """Upload every file in gs://<bucket>/rag/ that the corpus does not have yet."""
    return await rag_engine_handler.sync_bucket()


class RagImportRequest(BaseModel):
    gcs_uris: list[str]


@agent_router.post("/rag/import")
async def import_rag_files(body: RagImportRequest) -> dict:
    """Import files from GCS URIs into the RAG corpus."""
    if not rag_engine_handler.available:
        return {"status": "error", "message": "RAG engine not available"}
    return await rag_engine_handler.import_files(body.gcs_uris)


@agent_router.delete("/rag/files")
async def delete_rag_file(
    file_name: str = Query(..., description="RAG file resource name"),
) -> dict:
    """Delete a file from the RAG corpus."""
    if not rag_engine_handler.available:
        return {"status": "error", "message": "RAG engine not available"}
    return await rag_engine_handler.delete_file(file_name)
