"""
In-memory background jobs of the API (POST /api/variables, POST /api/discover).

Jobs run in a daemon thread; state lives in this process only (lost on restart) and is polled via
GET /api/jobs/{job_id}. The work functions of other branches are imported lazily: if a module or
function is not there yet, the job fails with an explicit message instead of crashing the API.

chDB lock
---------
chDB locks its data directory per process: while the API process holds the session, a subprocess
that needs the DB (e.g. Vibe calling `bp experiment`) fails with "Cannot lock file .../status".
`db_released()` frees it for the duration of such a step: it takes `db.LOCK` (other threads' queries
wait), closes the session (`db.close()`) and sets `DB_RELEASED` so read endpoints answer 503 fast
instead of queueing; the next query after the block reopens the session lazily.
With ClickHouse Cloud there is nothing to release (every process opens its own connection), so it does
nothing and the API keeps answering while the job runs.
"""

from __future__ import annotations

import importlib
import threading
import traceback
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone

import pandas as pd

from .. import config, db

DB_RELEASED = threading.Event()


@contextmanager
def db_released():
    match db.STORAGE:
        case db.Storage.CLOUD:
            yield
        case db.Storage.LOCAL:
            with db.LOCK:
                db.close()
                DB_RELEASED.set()
                try:
                    yield
                finally:
                    DB_RELEASED.clear()


class HookUnavailable(RuntimeError):
    pass


def hook(module: str, func: str) -> Callable:
    """Lazily resolve `module.func` from another branch, or raise a clear HookUnavailable."""
    try:
        mod = importlib.import_module(module)
    except ImportError as e:
        raise HookUnavailable(f"module {module} unavailable ({e})") from e
    fn = getattr(mod, func, None)
    if not callable(fn):
        raise HookUnavailable(f"function {module}.{func} not found")
    return fn


# --------------------------------------------------------------------------- registry
_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def submit(kind: str, fn: Callable, *args, **kwargs) -> str:
    job_id = f"job-{uuid.uuid4().hex[:10]}"
    job = {"job_id": job_id, "kind": kind, "status": "queued", "log": [], "result": {}, "created_at": _now()}
    with _JOBS_LOCK:
        _JOBS[job_id] = job

    def log(msg: str) -> None:
        with _JOBS_LOCK:
            job["log"].append(f"{_now()} {msg}")

    def run() -> None:
        with _JOBS_LOCK:
            job["status"] = "running"
        try:
            res = fn(log, *args, **kwargs)
            with _JOBS_LOCK:
                job["result"] = res or {}
                job["status"] = "done"
            log("done")
        except Exception as e:  # noqa: BLE001 - report every failure on the job
            log(f"failed: {type(e).__name__}: {e}")
            if not isinstance(e, (HookUnavailable, ValueError)):
                log(traceback.format_exc(limit=3))
            with _JOBS_LOCK:
                job["status"] = "failed"
                job["result"] = {"error": str(e)}
        finally:
            from . import views  # a job writes (configs, forecasts, proposals): re-read the dashboards

            views.SNAPSHOTS.invalidate()

    threading.Thread(target=run, name=job_id, daemon=True).start()
    return job_id


def get(job_id: str) -> dict | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return (
            None
            if job is None
            else {k: (list(v) if isinstance(v, list) else v) for k, v in job.items() if k != "created_at"}
        )


# --------------------------------------------------------------------------- work functions
def current_frozen_vars(target: str) -> list[str]:
    df = db.query_df("SELECT vars FROM {db}.frozen_configs FINAL WHERE target = {t:String}", {"t": target})
    return list(df.iloc[0]["vars"]) if len(df) else []


def reintegrate_variable(log, target: str, name: str) -> dict:
    """Add `name` to `target`'s frozen config, re-validate, re-forecast, re-propose.

    Plug points:
      - `biscuitpilot.tuner.run.validate_variables(target, vars) -> dict`
        evaluates a variable set on the validation folds (may run `bp experiment` subprocesses,
        hence `db_released()`); expected keys: wape (mean), baseline_wape, per_fold (optional).
      - `biscuitpilot.forecast.runner.forecast(target, variables, decision, horizon)` (docs/contracts.md)
        -> DataFrame series_id, period, p10, p50, p90; written here as a new kind='live' run.
      - `biscuitpilot.prescribe.procurement.propose`.
    """
    if target not in config.TARGETS:
        raise ValueError(f"unknown target: {target} (expected: {', '.join(config.TARGETS)})")
    if not name or not name.strip():
        raise ValueError("empty variable name")
    name = name.strip()
    # Resolve every hook first: fail before writing anything if a branch is missing.
    validate = hook("biscuitpilot.tuner.run", "validate_variables")
    forecast = hook("biscuitpilot.forecast.runner", "forecast")
    from ..prescribe import procurement

    base = current_frozen_vars(target)
    new_vars = base + ([name] if name not in base else [])
    log(f"current frozen config ({target}): {base or '[]'} -> {new_vars}")

    log("validating on the folds (tuner)...")
    with db_released():
        val = validate(target, new_vars) or {}
    log(f"validation: {val}")

    run_id = f"reintegrate-{uuid.uuid4().hex[:8]}"
    now = pd.Timestamp.now(tz="UTC")
    db.insert_df(
        "frozen_configs",
        pd.DataFrame(
            [
                {
                    "target": target,
                    "vars": new_vars,
                    "run_id": run_id,
                    "langfuse_trace_id": str(val.get("trace_id", "")),
                    "rationale": f"Variable '{name}' reintegrated manually from the dashboard; validation: {val}",
                    "frozen_at": now,
                }
            ]
        ),
    )
    log("frozen config updated")

    log("new live forecast...")
    fc = forecast(target, new_vars, config.LIVE_DECISION, config.HORIZON)
    fc = fc.assign(
        run_id=run_id,
        kind="live",
        target=target,
        decision_period=config.LIVE_DECISION,
        model=config.TIMESTRAL_FINAL_MODEL,
        config_vars=[new_vars] * len(fc),
        method="timestral_enriched",
        created_at=now,
    )
    db.insert_df(
        "forecasts",
        fc[
            [
                "run_id",
                "kind",
                "target",
                "series_id",
                "decision_period",
                "period",
                "p10",
                "p50",
                "p90",
                "model",
                "config_vars",
                "method",
                "created_at",
            ]
        ],
    )
    log(f"{len(fc)} forecast points written (run {run_id})")

    log("new purchase proposals...")
    props = procurement.propose(None, config.LIVE_DECISION)
    log(f"{len(props)} proposals (run {props['run_id'].iloc[0] if len(props) else '-'})")
    return {
        "target": target,
        "vars": new_vars,
        "validation": val,
        "forecast_run_id": run_id,
        "proposal_run_id": props["run_id"].iloc[0] if len(props) else None,
        "n_proposals": len(props),
    }


def discover(log, query: str) -> dict:
    """H agent (computer use) discovering external signals.

    `biscuitpilot.discover.events.discover(query) -> dict` (writes `external_signals` itself). Runs in-process; if it ever shells out to `bp ...`, wrap the
    call in `db_released()`.
    """
    if not query or not query.strip():
        raise ValueError("empty query")
    fn = hook("biscuitpilot.discover.events", "discover")
    log(f"H agent: '{query}'")
    res = fn(query.strip())
    return res if isinstance(res, dict) else {"result": res}
