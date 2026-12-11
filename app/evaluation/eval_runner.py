"""Run ADK evaluations from the web app (🧪 Evals page) and keep their history.

The eval sets are the same files ``adk web evals`` and ``adk eval`` use:

    evals/<agent>/agent.py               root_agent = the agent under test
    evals/<agent>/*.evalset.json         EvalSet with EvalCases (ADK schema)
    evals/<agent>/test_config.json       default criteria (metrics, thresholds, judge)

A run goes through ADK's ``LocalEvalService`` (inference, then scoring) – exactly what
``adk eval`` does – and is stored as one JSON file per run in the bucket
(``EVAL_RESULTS_PREFIX``) or locally (``EVAL_RESULTS_DIR``), so the page can chart the
history. Runs are synchronous (one request), so they also work on Cloud Run without
background CPU.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app import config

logger = logging.getLogger(__name__)

# Metrics the page offers. "judge": scored by an LLM (EVAL_JUDGE_MODEL) – needs rubrics
# or a reference answer. Defaults come from test_config.json where present.
METRICS: list[dict[str, Any]] = [
    {"name": "tool_trajectory_avg_score", "label": "Tool trajectory", "threshold": 1.0,
     "options": {"match_type": "IN_ORDER"},
     "help": "Did the agent call the expected tools with the expected arguments (in order, extra calls allowed)? 1 = yes, 0 = no."},
    {"name": "tool_parameter_match", "label": "Tool parameters", "threshold": 1.0,
     "help": "Share of expected tool calls whose name and arguments match the actual calls."},
    {"name": "response_match_score", "label": "Response match (ROUGE-1)", "threshold": 0.35,
     "help": "Word overlap of the answer with the reference answer (0–1). Paraphrases score low – use as a rough signal."},
    {"name": "final_response_match_v2", "label": "Answer correct (LLM judge)", "threshold": 0.8, "judge": True,
     "help": "An LLM judge decides whether the answer agrees with the reference answer."},
    {"name": "rubric_based_final_response_quality_v1", "label": "Answer rubrics (LLM judge)", "threshold": 0.8, "judge": True,
     "help": "An LLM judge checks each FINAL_RESPONSE_QUALITY rubric of the case (share fulfilled)."},
    {"name": "rubric_based_tool_use_quality_v1", "label": "Tool-use rubrics (LLM judge)", "threshold": 0.8, "judge": True,
     "help": "An LLM judge checks each TOOL_USE_QUALITY rubric of the case (share fulfilled)."},
]
_METRIC_BY_NAME = {m["name"]: m for m in METRICS}

# Informational metrics ADK always adds (no threshold, never pass/fail).
EFFICIENCY = {
    "tool_call_count_v1": "tool_calls",
    "inference_call_count_v1": "llm_calls",
    "token_usage_v1": "tokens",
    "invocation_duration_v1": "seconds",
}

_run_lock = asyncio.Lock()


# ── Eval sets ───────────────────────────────────────────────────────────


def _evals_root() -> Path:
    return Path(config.EVALS_PATH)


def _agent_dir(agent: str) -> Path:
    path = (_evals_root() / agent).resolve()
    if path.parent != _evals_root().resolve() or not (path / "agent.py").is_file():
        raise ValueError(f"Unknown eval agent '{agent}'")
    return path


def _text(content: dict | None) -> str:
    return "\n".join(p.get("text", "") for p in ((content or {}).get("parts") or []) if p.get("text"))


def _default_criteria(agent_dir: Path) -> dict[str, Any]:
    path = agent_dir / "test_config.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8")).get("criteria", {})
    return {"tool_trajectory_avg_score": 1.0, "response_match_score": 0.35}


def list_eval_sets() -> list[dict[str, Any]]:
    """Every eval set with its cases (question, expected tools, reference answer, rubrics)."""
    sets = []
    root = _evals_root()
    if not root.is_dir():
        return sets
    for agent_dir in sorted(p for p in root.iterdir() if (p / "agent.py").is_file()):
        criteria = _default_criteria(agent_dir)
        for file in sorted(agent_dir.glob("*.evalset.json")):
            data = json.loads(file.read_text(encoding="utf-8"))
            cases = []
            for case in data.get("eval_cases", []):
                turns = [{
                    "question": _text(inv.get("user_content")),
                    "reference": _text(inv.get("final_response")),
                    "tools": [{"name": t.get("name"), "args": t.get("args") or {}}
                              for t in ((inv.get("intermediate_data") or {}).get("tool_uses") or [])],
                } for inv in case.get("conversation") or []]
                rubrics = [{"id": r.get("rubric_id"), "type": r.get("type"),
                            "text": (r.get("rubric_content") or {}).get("text_property", "")}
                           for r in case.get("rubrics") or []]
                cases.append({"id": case.get("eval_id"), "turns": turns, "rubrics": rubrics})
            sets.append({
                "agent": agent_dir.name,
                "id": data.get("eval_set_id"),
                "name": data.get("name") or data.get("eval_set_id"),
                "description": data.get("description", ""),
                "file": f"evals/{agent_dir.name}/{file.name}",
                "cases": cases,
                "default_metrics": [
                    {"name": name, "threshold": (c if isinstance(c, (int, float)) else c.get("threshold"))}
                    for name, c in criteria.items()
                ],
            })
    return sets


def _find_set(agent: str, eval_set_id: str) -> tuple[Path, Path]:
    agent_dir = _agent_dir(agent)
    for file in agent_dir.glob("*.evalset.json"):
        if json.loads(file.read_text(encoding="utf-8")).get("eval_set_id") == eval_set_id:
            return agent_dir, file
    raise ValueError(f"No eval set '{eval_set_id}' for '{agent}'")


def _load_root_agent(agent_dir: Path):
    """Import evals/<agent>/agent.py and return its root_agent (like adk web / adk eval)."""
    module_name = f"_eval_agent_{agent_dir.name}"
    if module_name in sys.modules:
        return sys.modules[module_name].root_agent
    spec = importlib.util.spec_from_file_location(module_name, agent_dir / "agent.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)  # a failed import must not stick until the next restart
        raise
    return module.root_agent


# ── Running ─────────────────────────────────────────────────────────────


def _criteria_for(agent_dir: Path, metrics: list[dict] | None) -> dict[str, Any]:
    """Selected metrics + thresholds → EvalConfig criteria (judge model and options added)."""
    defaults = _default_criteria(agent_dir)
    if not metrics:
        metrics = [{"name": n, "threshold": (c if isinstance(c, (int, float)) else c.get("threshold"))}
                   for n, c in defaults.items()]
    criteria: dict[str, Any] = {}
    for m in metrics:
        name = m.get("name")
        info = _METRIC_BY_NAME.get(name)
        if not info:
            raise ValueError(f"Unknown metric '{name}'")
        threshold = float(m.get("threshold", info["threshold"]))
        base = defaults.get(name)
        criterion: dict[str, Any] = dict(base) if isinstance(base, dict) else {}
        criterion.update(info.get("options") or {}, **({} if not isinstance(base, dict) else
                                                     {k: v for k, v in base.items() if k in ("match_type",)}))
        criterion["threshold"] = threshold
        if info.get("judge"):
            options = criterion.setdefault("judge_model_options", {})
            options.setdefault("judge_model", config.EVAL_JUDGE_MODEL)
            options.setdefault("num_samples", 1)
        criteria[name] = criterion if len(criterion) > 1 else threshold
    return criteria


def _calls(invocation) -> list[dict]:
    from google.adk.evaluation.eval_case import get_all_tool_calls

    if invocation is None:
        return []
    return [{"name": c.name, "args": c.args or {}} for c in get_all_tool_calls(invocation.intermediate_data)]


def _content_text(content) -> str:
    if content and content.parts:
        return "\n".join(p.text for p in content.parts if getattr(p, "text", None))
    return ""


def _status(value) -> str:
    name = getattr(value, "name", str(value))
    return {"PASSED": "passed", "FAILED": "failed"}.get(name, "not_evaluated")


def _metric_result(result, rubric_texts: dict[str, str]) -> dict[str, Any]:
    details = result.details
    out: dict[str, Any] = {
        "name": result.metric_name,
        "score": result.score,
        "threshold": result.threshold,
        "status": _status(result.eval_status),
    }
    if details and details.rubric_scores:
        out["rubrics"] = [{"id": r.rubric_id, "text": rubric_texts.get(r.rubric_id, ""),
                           "score": r.score, "rationale": r.rationale or ""} for r in details.rubric_scores]
    return out


def _efficiency(results) -> dict[str, Any]:
    eff: dict[str, Any] = {}
    for r in results:
        key = EFFICIENCY.get(r.metric_name)
        if not key:
            continue
        eff[key] = r.score
        d = r.details
        if d and d.token_usage_details:
            t = d.token_usage_details
            eff["tokens"] = t.total_tokens
            eff["token_details"] = {"input": t.input_tokens, "output": t.output_tokens,
                                    "reasoning": t.reasoning_tokens, "cached": t.cached_tokens}
        if d and d.duration_details:
            eff["seconds"] = d.duration_details.total_seconds
            eff["model_seconds"] = d.duration_details.model_seconds
            eff["tool_seconds"] = d.duration_details.tool_seconds
    return eff


async def run_eval(agent: str, eval_set_id: str, *, case_ids: list[str] | None = None,
                   metrics: list[dict] | None = None, num_runs: int = 1) -> dict[str, Any]:
    """Run one eval set (optionally some cases) and store the result. One run at a time."""
    from google.adk.evaluation.base_eval_service import (
        EvaluateConfig, EvaluateRequest, InferenceConfig, InferenceRequest)
    from google.adk.evaluation.eval_config import EvalConfig, get_eval_metrics_from_config
    from google.adk.evaluation.eval_set import EvalSet
    from google.adk.evaluation.in_memory_eval_sets_manager import InMemoryEvalSetsManager
    from google.adk.evaluation.local_eval_service import LocalEvalService
    from google.adk.utils.context_utils import Aclosing

    agent_dir, file = _find_set(agent, eval_set_id)
    num_runs = max(1, min(3, int(num_runs or 1)))  # a run must finish within one request
    criteria = _criteria_for(agent_dir, metrics)
    eval_config = EvalConfig.model_validate({"criteria": criteria})
    eval_metrics = get_eval_metrics_from_config(eval_config)

    eval_set = EvalSet.model_validate_json(file.read_text(encoding="utf-8"))
    # Rubric ids are only unique within a case (e.g. "cites_kb" in several cases).
    rubric_texts = {c.eval_id: {r.rubric_id: r.rubric_content.text_property for r in (c.rubrics or [])}
                    for c in eval_set.eval_cases}
    manager = InMemoryEvalSetsManager()
    manager.create_eval_set(app_name=agent, eval_set_id=eval_set.eval_set_id)
    for case in eval_set.eval_cases:
        manager.add_eval_case(app_name=agent, eval_set_id=eval_set.eval_set_id, eval_case=case)

    if _run_lock.locked():
        raise RuntimeError("Another eval is running – wait until it has finished.")
    async with _run_lock:
        started = time.time()
        root_agent = await asyncio.to_thread(_load_root_agent, agent_dir)
        service = LocalEvalService(root_agent=root_agent, eval_sets_manager=manager)
        request = InferenceRequest(app_name=agent, eval_set_id=eval_set.eval_set_id,
                                   eval_case_ids=case_ids or None,
                                   inference_config=InferenceConfig(num_runs=num_runs))
        inferences = []
        async with Aclosing(service.perform_inference(inference_request=request)) as agen:
            async for item in agen:
                inferences.append(item)
        case_results = []
        async with Aclosing(service.evaluate(evaluate_request=EvaluateRequest(
                inference_results=inferences,
                evaluate_config=EvaluateConfig(eval_metrics=eval_metrics)))) as agen:
            async for item in agen:
                case_results.append(item)
        duration = time.time() - started

    errors = [f"{i.eval_case_id}: {i.error_message}" for i in inferences if getattr(i, "error_message", None)]
    cases = []
    for cr in case_results:
        overall = [r for r in cr.overall_eval_metric_results if r.metric_name not in EFFICIENCY]
        metric_rows = [_metric_result(r, rubric_texts.get(cr.eval_id, {})) for r in overall]
        # The overall rubric rationale is only "aggregated" – take the judge's own words
        # from the invocation (one-turn cases) or join them per turn.
        per_turn: dict[tuple[str, str], list[str]] = {}
        for turn_no, inv in enumerate(cr.eval_metric_result_per_invocation, 1):
            for r in inv.eval_metric_results:
                for rs in (r.details.rubric_scores if r.details else None) or []:
                    if rs.rationale:
                        prefix = f"Turn {turn_no}: " if len(cr.eval_metric_result_per_invocation) > 1 else ""
                        per_turn.setdefault((r.metric_name, rs.rubric_id), []).append(prefix + rs.rationale)
        for row in metric_rows:
            for rub in row.get("rubrics", []):
                if (row["name"], rub["id"]) in per_turn:
                    rub["rationale"] = "\n".join(per_turn[(row["name"], rub["id"])])
        cases.append({
            "id": cr.eval_id,
            "run": (cr.repetition_index or 0) + 1,
            "status": _status(cr.final_eval_status),
            "metrics": metric_rows,
            "efficiency": _efficiency(cr.overall_eval_metric_results),
            "turns": [{
                "question": _content_text(inv.actual_invocation.user_content),
                "answer": _content_text(inv.actual_invocation.final_response),
                "reference": _content_text(inv.expected_invocation.final_response) if inv.expected_invocation else "",
                "actual_tools": _calls(inv.actual_invocation),
                "expected_tools": _calls(inv.expected_invocation),
            } for inv in cr.eval_metric_result_per_invocation],
        })
    cases.sort(key=lambda c: (c["id"], c["run"]))

    summary = []
    for name, criterion in criteria.items():
        threshold = criterion if isinstance(criterion, (int, float)) else criterion["threshold"]
        found = [m for c in cases for m in c["metrics"] if m["name"] == name]
        scores = [m["score"] for m in found if m["score"] is not None]
        summary.append({
            "name": name, "label": _METRIC_BY_NAME[name]["label"], "threshold": threshold,
            "score": sum(scores) / len(scores) if scores else None,
            "passed": sum(m["status"] == "passed" for m in found), "total": len(found),
            "status": ("not_evaluated" if not scores else
                       "passed" if all(m["status"] == "passed" for m in found) else "failed"),
        })
    run = {
        "id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6],
        "at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "agent": agent, "eval_set_id": eval_set.eval_set_id, "num_runs": num_runs,
        "judge_model": config.EVAL_JUDGE_MODEL if any(_METRIC_BY_NAME[n].get("judge") for n in criteria) else None,
        "duration": round(duration, 1),
        "status": ("error" if errors and not cases else
                   "passed" if cases and all(c["status"] == "passed" for c in cases) else "failed"),
        "errors": errors,
        "summary": summary,
        "cases": cases,
    }
    await asyncio.to_thread(get_results_store().save, run)
    return run


# ── History store ───────────────────────────────────────────────────────


class _LocalResults:
    def __init__(self, root: Path):
        self.root = root

    def describe(self) -> str:
        return str(self.root)

    def save(self, run: dict) -> None:
        path = self.root / run["agent"] / run["eval_set_id"] / f"{run['id']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")

    def load_all(self, agent: str, eval_set_id: str) -> list[dict]:
        folder = self.root / agent / eval_set_id
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []

    def delete(self, agent: str, eval_set_id: str, run_id: str) -> bool:
        path = self.root / agent / eval_set_id / f"{run_id}.json"
        if path.is_file():
            path.unlink()
            return True
        return False


class _GcsResults:
    def __init__(self, bucket: str, prefix: str):
        from google.cloud import storage

        self.bucket = storage.Client(project=config.GOOGLE_CLOUD_PROJECT).bucket(bucket)
        self.prefix = prefix.rstrip("/") + "/"

    def describe(self) -> str:
        return f"gs://{self.bucket.name}/{self.prefix}"

    def save(self, run: dict) -> None:
        blob = self.bucket.blob(f"{self.prefix}{run['agent']}/{run['eval_set_id']}/{run['id']}.json")
        blob.upload_from_string(json.dumps(run, ensure_ascii=False), content_type="application/json")

    def load_all(self, agent: str, eval_set_id: str) -> list[dict]:
        blobs = sorted(self.bucket.list_blobs(prefix=f"{self.prefix}{agent}/{eval_set_id}/"), key=lambda b: b.name)
        return [json.loads(b.download_as_text()) for b in blobs if b.name.endswith(".json")]

    def delete(self, agent: str, eval_set_id: str, run_id: str) -> bool:
        blob = self.bucket.blob(f"{self.prefix}{agent}/{eval_set_id}/{run_id}.json")
        if blob.exists():
            blob.delete()
            return True
        return False


_store = None


def get_results_store():
    """Bucket if one is configured (Cloud Run and local Docker share the history), else local."""
    global _store
    if _store is None:
        if config.GOOGLE_CLOUD_STORAGE_BUCKET and config.OKF_LEARNED_STORE == "gcs":
            try:
                _store = _GcsResults(config.GOOGLE_CLOUD_STORAGE_BUCKET, config.EVAL_RESULTS_PREFIX)
            except Exception as e:  # no credentials → keep the history locally
                logger.warning("Eval history: bucket not available (%s) – using %s", e, config.EVAL_RESULTS_DIR)
        if _store is None:
            _store = _LocalResults(Path(config.EVAL_RESULTS_DIR))
    return _store


def history(agent: str, eval_set_id: str) -> list[dict]:
    _find_set(agent, eval_set_id)  # validates the names
    return get_results_store().load_all(agent, eval_set_id)


def delete_run(agent: str, eval_set_id: str, run_id: str) -> bool:
    _find_set(agent, eval_set_id)
    if not run_id.replace("-", "").isalnum():
        raise ValueError("Invalid run id")
    return get_results_store().delete(agent, eval_set_id, run_id)
