"""OpenTelemetry setup — exports traces to Google Cloud Trace via OTLP.

ADK already emits OTel spans following the GenAI semantic conventions
(``invoke_agent``, ``generate_content``, ``execute_tool``, ...) through the
global tracer provider, so installing a provider here is enough to capture the
full agent execution flow alongside FastAPI / httpx / requests HTTP spans.

Spans are exported with ADK's ``get_gcp_exporters`` helper, which sends them
over OTLP to ``telemetry.googleapis.com`` (the replacement for the deprecated
``CloudTraceSpanExporter``). This needs the Telemetry API enabled and
``roles/cloudtrace.agent`` (or ``roles/telemetry.tracesWriter``) on the
runtime service account.

Traces:
- Every chat request (a message or an approval answer) is its **own trace**, rooted
  in a ``chat <agent>`` span (see ``chat_request_span``), with the ADK spans below
  it. Without this, everything a browser tab does would land in one long trace –
  the WebSocket connection's. The WebSocket span is kept as a link.
- Sampling ignores a "not sampled" decision from Cloud Run's front end
  (``traceparent`` with flag 00, which Cloud Run sends for most requests);
  otherwise almost nothing would be recorded in the cloud. The ratio
  ``OTEL_TRACES_SAMPLER_RATIO`` applies instead; the trace id is kept, so logs and
  request logs still link to the trace.
- Health checks and the per-frame WebSocket send/receive spans are not traced.

Behaviour:
- On Cloud Run (``K_SERVICE`` set) — enabled by default, exports to Cloud Trace.
- Locally — disabled unless ``OTEL_ENABLED=true``.
- Force-disable anywhere with ``OTEL_ENABLED=false``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

import structlog
from fastapi import FastAPI

from app.config import GOOGLE_CLOUD_PROJECT, IS_CLOUD_RUN

logger = structlog.get_logger(__name__)

_initialised = False


def _enabled() -> bool:
    override = os.getenv("OTEL_ENABLED")
    if override is not None:
        return override.strip().lower() in {"1", "true", "yes", "on"}
    return IS_CLOUD_RUN


def configure_telemetry(app: FastAPI) -> None:
    """Install the Cloud Trace (OTLP) exporter and instrument the FastAPI app.

    Safe to call multiple times — only the first call has effect.
    """
    global _initialised
    if _initialised:
        return

    if not _enabled():
        logger.info("telemetry.disabled", reason="OTEL_ENABLED not set and not on Cloud Run")
        return

    try:
        import google.auth
        from google.adk.telemetry.google_cloud import get_gcp_exporters
        from opentelemetry import trace
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.instrumentation.requests import RequestsInstrumentor
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.sampling import ALWAYS_ON, ParentBased, TraceIdRatioBased
    except ImportError as exc:
        logger.warning("telemetry.import_failed", error=str(exc))
        return

    service_name = os.getenv("K_SERVICE", "agentic-ai-engineering")
    sample_ratio = float(os.getenv("OTEL_TRACES_SAMPLER_RATIO", "1.0"))

    try:
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        hooks = get_gcp_exporters(
            enable_cloud_tracing=True,
            google_auth=(credentials, GOOGLE_CLOUD_PROJECT),
        )
    except Exception as exc:  # no ADC credentials, etc.
        logger.warning("telemetry.exporter_failed", error=str(exc))
        return

    if not hooks.span_processors:
        logger.warning("telemetry.no_exporter", reason="OTLP exporter unavailable")
        return

    provider = TracerProvider(
        resource=Resource.create(
            {SERVICE_NAME: service_name, "gcp.project_id": GOOGLE_CLOUD_PROJECT}
        ),
        # Cloud Run's front end sends a traceparent marked "not sampled" – don't follow it.
        sampler=ParentBased(
            root=TraceIdRatioBased(sample_ratio),
            remote_parent_sampled=ALWAYS_ON,
            remote_parent_not_sampled=TraceIdRatioBased(sample_ratio),
        ),
    )
    for processor in hooks.span_processors:
        provider.add_span_processor(processor)
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="health",  # Cloud Run / Docker health checks
        exclude_spans=["send", "receive"],  # one span per WebSocket frame is noise
    )
    HTTPXClientInstrumentor().instrument()
    RequestsInstrumentor().instrument()

    _initialised = True
    logger.info(
        "telemetry.enabled",
        exporter="otlp:telemetry.googleapis.com",
        project=GOOGLE_CLOUD_PROJECT,
        service=service_name,
        sample_ratio=sample_ratio,
    )


@contextmanager
def chat_request_span(name: str, attributes: dict | None = None) -> Iterator[None]:
    """Run one chat request in its own trace, linked to the WebSocket connection's span.

    A no-op tracer is used when telemetry is off, so this is always safe to call.
    """
    from opentelemetry import context, trace

    current = trace.get_current_span().get_span_context()
    links = [trace.Link(current)] if current.is_valid else []
    tracer = trace.get_tracer("app.chat")
    with tracer.start_as_current_span(
        name,
        context=context.Context(),  # a new trace, not a child of the WebSocket span
        kind=trace.SpanKind.SERVER,
        links=links,
        attributes={k: v for k, v in (attributes or {}).items() if v is not None},
    ):
        yield
