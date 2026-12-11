"""Application configuration and structured logging setup."""

import logging
import os

import structlog

# ---------------------------------------------------------------------------
# Environment detection
# ---------------------------------------------------------------------------
# Cloud Run sets K_SERVICE automatically; if present we are running in the cloud.
IS_CLOUD_RUN: bool = "K_SERVICE" in os.environ

# Only load .env file for local development
if not IS_CLOUD_RUN:
    from dotenv import load_dotenv
    load_dotenv()


# ---------------------------------------------------------------------------
# Application settings
# ---------------------------------------------------------------------------

USER_ID = "user-12345"  # In a real application, this would be dynamic and based on the authenticated user

# Automatically set to "gcp" on Cloud Run, "console" locally
LOG_ENV: str = "gcp" if IS_CLOUD_RUN else "console"

# Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")


# ---------------------------------------------------------------------------
# Google Cloud Platform settings (from env vars)
# ---------------------------------------------------------------------------

GOOGLE_CLOUD_PROJECT: str = os.getenv("GOOGLE_CLOUD_PROJECT", "agentic-ai-eng-489113")
# Region for Gemini, RAG Engine, Sessions and Memory Bank. europe-west3 (Frankfurt)
# offers all of them (RAG Engine GA) in one EU region.
GOOGLE_CLOUD_LOCATION: str = os.getenv("GOOGLE_CLOUD_LOCATION", "europe-west3")
GOOGLE_CLOUD_STORAGE_BUCKET: str = os.getenv("GOOGLE_CLOUD_STORAGE_BUCKET", "agentic-ai-eng-bucket-ew3")

# Default agent to use when a connection starts
DEFAULT_AGENT_ID: str = os.getenv("DEFAULT_AGENT_ID", "greeting_agent")

# Default LLM model for agents (must be served in GOOGLE_CLOUD_LOCATION;
# gemini-3.5-flash is the newest Flash available in europe-west3).
DEFAULT_LLM_MODEL: str = os.getenv("DEFAULT_LLM_MODEL", "gemini-3.5-flash")

# Location for the agents' Gemini calls only (sessions, Memory Bank and RAG stay in their
# regions). The "eu" multi-region keeps processing in the EU and has far more capacity than
# a single region: in europe-west3 requests were often queued for 60+ s or failed with 429.
LLM_LOCATION: str = os.getenv("LLM_LOCATION", "eu")

# Client-side retries for LLM calls (mitigates 429 RESOURCE_EXHAUSTED and transient 5xx).
# Exponential backoff with jitter: initial_delay, initial_delay*2, ... capped at max_delay.
# See https://adk.dev/agents/models/google-gemini/#error-code-429-resource_exhausted
LLM_RETRY_ATTEMPTS: int = int(os.getenv("LLM_RETRY_ATTEMPTS", "5"))
LLM_RETRY_INITIAL_DELAY: float = float(os.getenv("LLM_RETRY_INITIAL_DELAY", "1"))
LLM_RETRY_MAX_DELAY: float = float(os.getenv("LLM_RETRY_MAX_DELAY", "30"))


# ---------------------------------------------------------------------------
# Agent team controls (defaults; the UI can change them per session)
# ---------------------------------------------------------------------------

# Level 3 – dynamic planning: max worker calls the orchestrator may make per request.
TEAM_MAX_WORKER_CALLS: int = int(os.getenv("TEAM_MAX_WORKER_CALLS", "8"))

# Level 4 – dynamic team building: may the orchestrator create new specialists at runtime?
# "off" | "ask" (user approves each one) | "auto"
TEAM_SPAWN_MODE: str = os.getenv("TEAM_SPAWN_MODE", "ask")
TEAM_MAX_SPAWNS: int = int(os.getenv("TEAM_MAX_SPAWNS", "2"))
# Tools a spawned specialist may receive (comma-separated): web_search, course_docs, files
TEAM_SPAWN_TOOLS: list[str] = [
    t.strip() for t in os.getenv("TEAM_SPAWN_TOOLS", "web_search,course_docs").split(",") if t.strip()
]

# Level 5 – self-organizing team: may peers hand work to each other?
# "off" | "ask" (user approves each handoff) | "auto"
TEAM_HANDOFF_MODE: str = os.getenv("TEAM_HANDOFF_MODE", "auto")
TEAM_MAX_HANDOFFS: int = int(os.getenv("TEAM_MAX_HANDOFFS", "6"))

# External agents (A2A) – may agents send requests to agents outside this app?
# "off" | "ask" (user approves each call – data leaves the app) | "auto"
TEAM_EXTERNAL_MODE: str = os.getenv("TEAM_EXTERNAL_MODE", "ask")
TEAM_MAX_EXTERNAL: int = int(os.getenv("TEAM_MAX_EXTERNAL", "2"))

# Knowledge base (OKF) – may agents add or update concepts?
# "off" | "ask" (user approves each concept) | "auto"
TEAM_OKF_MODE: str = os.getenv("TEAM_OKF_MODE", "ask")
TEAM_MAX_OKF: int = int(os.getenv("TEAM_MAX_OKF", "2"))


# ---------------------------------------------------------------------------
# External A2A agents
# ---------------------------------------------------------------------------

# KARP Research by SoulDriver: multi-model fact-checks and research cards (public, no key).
# Listed in the public A2A Registry (https://a2aregistry.org).
KARP_AGENT_CARD_URL: str = os.getenv(
    "KARP_AGENT_CARD_URL", "https://agents.souldriver.com.au/.well-known/agent-card.json"
)
# Summary Critic: the project's own evaluation agent, served over A2A as a separate service
# (external_agents/summary_critic – locally a Docker container, or a Hugging Face Space).
SUMMARY_CRITIC_CARD_URL: str = os.getenv(
    "SUMMARY_CRITIC_CARD_URL", "http://localhost:8001/.well-known/agent-card.json"
)
# Seconds to wait for an answer (a fact-check takes 10-45 s).
A2A_TIMEOUT: float = float(os.getenv("A2A_TIMEOUT", "120"))


# ---------------------------------------------------------------------------
# MCP server (Model Context Protocol) at /mcp
# ---------------------------------------------------------------------------

# Set to "false" to switch the MCP endpoint off entirely.
MCP_ENABLED: bool = os.getenv("MCP_ENABLED", "true").lower() == "true"

# API key clients must send as "Authorization: Bearer <key>" or "X-API-Key: <key>".
# Locally it is optional. On Cloud Run the MCP endpoint is only enabled when a key is set,
# so the public service never exposes free Gemini access.
MCP_API_KEY: str = os.getenv("MCP_API_KEY", "")

# Separate user scope for MCP conversations, so they never mix with the browser chat.
MCP_USER_ID: str = os.getenv("MCP_USER_ID", "mcp-user")

# Embedding model for Memory Bank similarity search. gemini-embedding-2 is not served
# in single EU regions, only via the "eu" multi-region endpoint (processing stays in the EU).
# Only applied when the Agent Runtime is created — an existing one keeps its model.
EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "gemini-embedding-2")
EMBEDDING_LOCATION: str = os.getenv("EMBEDDING_LOCATION", "eu")

# Embedding model for the RAG corpus. RAG Engine does not accept Gemini embedding
# models yet and requires the model in the corpus region; text-embedding-005 is the
# newest it supports (use text-multilingual-embedding-002 for non-English documents).
# Only applied when a corpus is created — an existing corpus keeps its model.
RAG_EMBEDDING_MODEL: str = os.getenv("RAG_EMBEDDING_MODEL", "text-embedding-005")

# Agent Platform Agent Runtime (formerly Vertex AI Agent Engine) ID (required for
# Sessions and Memory Bank). Auto-created on first start if empty.
AGENT_ENGINE_ID: str = os.getenv("AGENT_ENGINE_ID", "")

# Region for Agent Runtime (Sessions + Memory Bank). Defaults to GOOGLE_CLOUD_LOCATION.
MEMORY_BANK_LOCATION: str = os.getenv("MEMORY_BANK_LOCATION", GOOGLE_CLOUD_LOCATION)
# One shared memory for all agents: Memory Bank scope app_name (instead of one per agent).
MEMORY_SCOPE: str = os.getenv("MEMORY_SCOPE", "agentic_ai_engineering")

# Session backend – where chat sessions are stored:
#   "VERTEX"    VertexAiSessionService (Agent Runtime; persistent, default on Cloud Run)
#   "SQLITE"    SqliteSessionService, a local file (persistent, default locally)
#   "IN_MEMORY" InMemorySessionService (lost on restart)
SESSION_BACKEND: str = os.getenv("SESSION_BACKEND", "VERTEX" if IS_CLOUD_RUN else "SQLITE").upper()
# File for SESSION_BACKEND=SQLITE (relative to the working directory; /app/data in Docker).
SESSION_DB_PATH: str = os.getenv("SESSION_DB_PATH", "data/sessions.db")

# Agent Platform RAG Engine corpus resource name (auto-created if empty).
# Format: projects/{project}/locations/{location}/ragCorpora/{id}
RAG_CORPUS: str = os.getenv("RAG_CORPUS", "")
# Upload files in gs://<GOOGLE_CLOUD_STORAGE_BUCKET>/rag/ that the corpus does not have yet,
# in the background when the app starts ("false" to switch off).
RAG_AUTO_SYNC: bool = os.getenv("RAG_AUTO_SYNC", "true").lower() == "true"
# Max. course document searches per agent and request – stops an agent from rephrasing the
# same question again and again when the documents have no answer.
RAG_MAX_SEARCHES: int = max(1, int(os.getenv("RAG_MAX_SEARCHES", "3")))
# Max. web searches (google_search) per agent and request – each one is a separate model
# call of 5-60 s; without a hard limit a researcher sometimes searched 10 times.
WEB_MAX_SEARCHES: int = max(1, int(os.getenv("WEB_MAX_SEARCHES", "3")))

# OKF knowledge base: a directory of Markdown files in the Open Knowledge Format.
# Part of the image, so it works locally and on Cloud Run without any cloud service.
OKF_PATH: str = os.getenv("OKF_PATH", os.path.join(os.path.dirname(__file__), "knowledge", "okf"))
# The bundle grows: concepts the agents add (after your approval) and your reviews are
# stored as a "learned" layer on top of OKF_PATH – in gs://<bucket>/<OKF_LEARNED_PREFIX>
# (shared by the local app and Cloud Run, survives restarts), or in OKF_LEARNED_DIR
# when OKF_LEARNED_STORE=local.
OKF_LEARNED_STORE: str = os.getenv("OKF_LEARNED_STORE", "gcs").lower()  # "gcs" | "local"
OKF_LEARNED_PREFIX: str = os.getenv("OKF_LEARNED_PREFIX", "okf/").strip("/") + "/"
OKF_LEARNED_DIR: str = os.getenv("OKF_LEARNED_DIR", "data/okf_learned")
# How often (seconds) an instance checks the learned layer for changes by other instances.
OKF_REFRESH_SECONDS: int = int(os.getenv("OKF_REFRESH_SECONDS", "30"))
# Knowledge curator (all agents): after an answer that used outside knowledge (course
# documents, web, external agent, uploaded file) an LLM decides whether it holds lasting
# knowledge the bundle lacks. "off" | "suggest" (you accept in 📖 Knowledge) | "auto"
# (added as unverified). Default for the 🎛️ Settings box; at most N concepts per day.
OKF_CURATOR_MODE: str = os.getenv("OKF_CURATOR_MODE", "suggest").lower()
OKF_CURATOR_MAX_PER_DAY: int = int(os.getenv("OKF_CURATOR_MAX_PER_DAY", "10"))
OKF_CURATOR_MODEL: str = os.getenv("OKF_CURATOR_MODEL", DEFAULT_LLM_MODEL)

# Evaluation (🧪 Evals page): eval sets in EVALS_PATH/<agent>/*.evalset.json, results
# in gs://<bucket>/<EVAL_RESULTS_PREFIX> (or EVAL_RESULTS_DIR when OKF_LEARNED_STORE=local).
EVALS_PATH: str = os.getenv("EVALS_PATH", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evals"))
EVAL_RESULTS_PREFIX: str = os.getenv("EVAL_RESULTS_PREFIX", "evals/history/").strip("/") + "/"
EVAL_RESULTS_DIR: str = os.getenv("EVAL_RESULTS_DIR", "data/eval_history")
# Judge model of the LLM-as-judge metrics (ADK's default gemini-2.5-flash is not offered in europe-west3).
EVAL_JUDGE_MODEL: str = os.getenv("EVAL_JUDGE_MODEL", "gemini-3.5-flash")


# ---------------------------------------------------------------------------
# Gemini Enterprise Agent Platform initialization (formerly Vertex AI)
# ---------------------------------------------------------------------------

# FALSE when running outside GCP (e.g. Hugging Face Spaces) with the Google AI
# API key backend; Agent Runtime, Memory Bank and RAG Engine are then disabled.
# GOOGLE_GENAI_USE_ENTERPRISE replaces the deprecated GOOGLE_GENAI_USE_VERTEXAI;
# the old name is still honoured as a fallback.
USE_ENTERPRISE: bool = os.getenv(
    "GOOGLE_GENAI_USE_ENTERPRISE", os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
).upper() == "TRUE"


def publisher_model(model: str, location: str | None = None) -> str:
    """Return the full publisher-model resource name for *model*."""
    return (
        f"projects/{GOOGLE_CLOUD_PROJECT}/locations/{location or GOOGLE_CLOUD_LOCATION}"
        f"/publishers/google/models/{model}"
    )

# ---------------------------------------------------------------------------
# Structlog configuration
# ---------------------------------------------------------------------------

def configure_logging() -> None:
    """Configure structlog for either local console or GCP Cloud Logging.

    Call this once at application startup (e.g. in main.py / entrypoint).

    LOG_ENV="console"  → coloured, human-readable dev output
    LOG_ENV="gcp"      → JSON lines compatible with GCP Cloud Logging
    """
    log_level = getattr(logging, LOG_LEVEL.upper(), logging.INFO)

    # Shared processors applied to every log event
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
        _inject_otel_trace_context,
    ]

    if LOG_ENV == "gcp":
        # GCP Cloud Logging expects JSON with specific field names.
        # "severity" is mapped from the log level by the GCP processor.
        shared_processors += [
            # Rename "level" → "severity" for Cloud Logging
            _rename_level_to_severity,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ]
    else:
        # Local / console development output
        shared_processors += [
            structlog.dev.ConsoleRenderer(colors=True),
        ]

    structlog.configure(
        processors=shared_processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Also configure stdlib logging so third-party libraries respect the level
    logging.basicConfig(
        format="%(message)s",
        level=log_level,
    )


def _rename_level_to_severity(
    logger: logging.Logger,
    method_name: str,
    event_dict: structlog.types.EventDict,
) -> structlog.types.EventDict:
    """Rename ``level`` to ``severity`` for GCP Cloud Logging compatibility."""
    level = event_dict.pop("level", method_name)
    event_dict["severity"] = level.upper()
    return event_dict


def _inject_otel_trace_context(
    logger: logging.Logger,
    method_name: str,
    event_dict: structlog.types.EventDict,
) -> structlog.types.EventDict:
    """Attach the active OTel trace/span IDs in Cloud Logging's expected format.

    Cloud Logging shows a "View trace" link on entries that include
    ``logging.googleapis.com/trace`` and ``logging.googleapis.com/spanId``.
    """
    try:
        from opentelemetry import trace as _trace
    except ImportError:
        return event_dict

    span = _trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if not ctx or not ctx.is_valid:
        return event_dict

    trace_id = format(ctx.trace_id, "032x")
    span_id = format(ctx.span_id, "016x")
    event_dict["logging.googleapis.com/trace"] = (
        f"projects/{GOOGLE_CLOUD_PROJECT}/traces/{trace_id}"
    )
    event_dict["logging.googleapis.com/spanId"] = span_id
    event_dict["logging.googleapis.com/trace_sampled"] = bool(ctx.trace_flags.sampled)
    return event_dict