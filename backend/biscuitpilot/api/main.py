"""
FastAPI backend consumed by the Next.js frontend. Request and response models: api/schemas.py
(the contract, exported to schemas/openapi.json by `bp openapi`).

    bp serve [--port $PORT|8000] [--host 127.0.0.1] [--workers $WEB_CONCURRENCY|1]
    bp openapi [--check]        write schemas/openapi.json (--check: exit 1 if stale)

Handlers are sync (FastAPI threadpool). chDB access is serialised by `db.LOCK`; ClickHouse Cloud
queries run in parallel. While a job has released the chDB directory for a subprocess (see jobs.py),
DB-backed routes answer 503; /api/jobs/* never touches the DB so the frontend can keep polling.

The dashboard routes share one cached `views.Snapshot` (views.SNAPSHOTS): a page load reads the
database once. Every write request (any non-GET method) invalidates it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import asynccontextmanager
from datetime import date

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from .. import config, db, refdata
from ..prescribe import approvals
from . import jobs, resources, tuning, views
from . import schemas as s


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        db.init_schema()
    except Exception as e:  # noqa: BLE001 - surface at first request instead of refusing to boot
        print(f"[api] init_schema: {e}")
    yield


API_VERSION = "0.2.0"
app = FastAPI(
    title="BiscuitPilot API",
    version=API_VERSION,
    lifespan=lifespan,
    description="Forecast, then prescribe. " + config.DISCLAIMER + " Nothing is ordered without approval.",
)


@app.middleware("http")
async def invalidate_snapshot_after_writes(request: Request, call_next):
    try:
        return await call_next(request)
    finally:  # also when the handler raised: it may have written before failing
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            views.SNAPSHOTS.invalidate()  # non-blocking


app.add_middleware(
    CORSMiddleware,
    # comma-separated UI origins (prod: the deployed frontend URL); *.vercel.app previews always allowed
    allow_origins=[
        o.strip() for o in os.environ.get("BP_CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_methods=["*"],
    allow_headers=["*"],
)


def db_available() -> None:
    if jobs.DB_RELEASED.is_set():
        raise HTTPException(503, "Database temporarily released for a running job; retry in a moment.")


api = APIRouter(prefix="/api")
dbr = APIRouter(prefix="/api", dependencies=[Depends(db_available)])


# --------------------------------------------------------------------------- reads
@dbr.get("/overview", response_model=s.Overview)
def get_overview():
    return views.clean(views.overview(views.SNAPSHOTS.get()))


@dbr.get("/demand", response_model=s.Demand)
def get_demand():
    return views.clean(views.demand(views.SNAPSHOTS.get()))


@dbr.get("/materials", response_model=list[s.MaterialSummary])
def get_materials():
    return views.clean(views.materials(views.SNAPSHOTS.get()))


@dbr.get("/materials/{material_id}", response_model=s.MaterialDetail)
def get_material(material_id: str):
    if material_id not in refdata.materials_by_id():
        raise HTTPException(404, f"unknown material: {material_id}")
    return views.clean(views.material_detail(views.SNAPSHOTS.get(), material_id))


@dbr.get("/live-signals", response_model=list[s.LiveSignal])
def get_live_signals():
    """Applied external events of every material, most recently announced first (replaces reading
    /materials/{id} for each at-risk material)."""
    return views.clean(views.live_signals(views.SNAPSHOTS.get()))


@dbr.get("/suppliers", response_model=s.Suppliers)
def get_suppliers():
    return views.clean(views.suppliers(views.SNAPSHOTS.get()))


@dbr.get("/proposals", response_model=list[s.Proposal])
def get_proposals(status: str = Query("all", pattern="^(pending|approved|rejected|modified|all)$")):
    return views.clean(views.proposals(views.SNAPSHOTS.get(), status))


@dbr.get("/backtest", response_model=s.Backtest)
def get_backtest(
    decision: date | None = Query(
        None, description="backtest window (first month, YYYY-MM-01); default: the frozen holdout"
    ),
):
    return views.clean(views.backtest(decision))


@dbr.get("/experiments", response_model=s.Experiments)
def get_experiments():
    return views.clean(views.experiments())


# --------------------------------------------------------------------------- human decisions
def _decide(proposal_id: str, status: str, body: s.DecisionBody, qty: float | None = None):
    try:
        return views.clean(approvals.decide(proposal_id, status, body.decided_by, body.comment, qty))
    except approvals.ProposalNotFound:
        raise HTTPException(404, f"unknown proposal: {proposal_id}") from None
    except approvals.AlreadyExecutedError as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@dbr.post("/proposals/{proposal_id}/approve", response_model=s.Proposal)
def approve(proposal_id: str, body: s.DecisionBody):
    return _decide(proposal_id, "approved", body)


@dbr.post("/proposals/{proposal_id}/modify", response_model=s.Proposal)
def modify(proposal_id: str, body: s.ModifyBody):
    return _decide(proposal_id, "modified", body, body.qty)


@dbr.post("/proposals/{proposal_id}/reject", response_model=s.Proposal)
def reject(proposal_id: str, body: s.DecisionBody):
    return _decide(proposal_id, "rejected", body)


@dbr.post("/proposals/{proposal_id}/execute", response_model=s.ExecuteResult)
def execute(proposal_id: str):
    try:
        res = approvals.execute(proposal_id)
    except approvals.ProposalNotFound:
        raise HTTPException(404, f"unknown proposal: {proposal_id}") from None
    except approvals.NotApprovedError as e:
        raise HTTPException(409, str(e)) from e
    return {"po_id": res["po_id"], "status": res["status"]}


# --------------------------------------------------------------------------- jobs
@dbr.post("/variables", response_model=s.JobRef)
def post_variable(body: s.VariableBody):
    if body.target not in config.TARGETS:
        raise HTTPException(422, f"unknown target: {body.target}")
    return {"job_id": jobs.submit("variables", jobs.reintegrate_variable, body.target, body.name)}


@api.post("/discover", response_model=s.JobRef)
def post_discover(body: s.DiscoverBody):
    return {"job_id": jobs.submit("discover", jobs.discover, body.query)}


@api.get("/jobs/{job_id}", response_model=s.Job)
def get_job(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, f"unknown job: {job_id}")
    return job


@api.get(
    "/health", response_model=s.Health, responses={503: {"model": s.Health, "description": "database unavailable"}}
)
def health(response: Response):
    released = jobs.DB_RELEASED.is_set()
    try:
        version = None if released else db.schema_version()
    except Exception:  # noqa: BLE001 - health must answer even when the database does not
        version = None
    if version is None:
        response.status_code = 503
    return {
        "status": "ok" if version is not None else "unavailable",
        "database": config.DATABASE,
        "storage": db.STORAGE.value,
        "db_released": released,
        "schema_version": version,
    }


dbr.include_router(resources.router)
dbr.include_router(tuning.router)
app.include_router(dbr)
app.include_router(api)


OPENAPI_FILE = config.REPO_ROOT / "schemas" / "openapi.json"


def openapi_text() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def openapi_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="bp openapi", description="Write the API contract to schemas/openapi.json")
    ap.add_argument("--check", action="store_true", help="exit 1 if the committed file is stale")
    a = ap.parse_args(argv)
    text = openapi_text()
    if a.check:
        if not OPENAPI_FILE.exists() or OPENAPI_FILE.read_text() != text:
            print(f"{OPENAPI_FILE} is stale: run `make schema`", file=sys.stderr)
            return 1
        print(f"{OPENAPI_FILE.name} up to date")
        return 0
    OPENAPI_FILE.parent.mkdir(parents=True, exist_ok=True)
    OPENAPI_FILE.write_text(text)
    print(f"wrote {OPENAPI_FILE}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "openapi":
        return openapi_main(argv[1:])
    if argv and argv[0] == "serve":
        argv = argv[1:]
    ap = argparse.ArgumentParser(prog="bp serve", description="Start the FastAPI backend")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8000), help="default: $PORT, else 8000")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument(
        "--workers",
        type=int,
        default=int(os.environ.get("WEB_CONCURRENCY") or 1),
        help="uvicorn worker processes (default: $WEB_CONCURRENCY, else 1). Jobs live in one process: "
        "with more than one, GET /api/jobs/{id} may land on a worker that does not know the job.",
    )
    a = ap.parse_args(argv)
    import uvicorn

    workers = max(1, a.workers)
    match db.STORAGE:
        case db.Storage.CLOUD:  # fail fast: a prod API without its database is useless
            try:
                db.migrate()
            except Exception as e:  # noqa: BLE001
                print(f"cannot reach ClickHouse Cloud ({type(e).__name__}: {e})", file=sys.stderr)
                return 2
        case db.Storage.LOCAL if workers > 1:
            print("local chDB is held by one process: serving with 1 worker", file=sys.stderr)
            workers = 1

    print(
        f"BiscuitPilot API on http://{a.host}:{a.port}/api  "
        f"(database {config.DATABASE}, storage {db.STORAGE}, {workers} worker{'s' if workers > 1 else ''})"
    )
    if workers > 1:  # worker processes import the app themselves
        uvicorn.run("biscuitpilot.api.main:app", host=a.host, port=a.port, workers=workers, log_level="info")
    else:
        uvicorn.run(app, host=a.host, port=a.port, log_level="info")
    return 0
