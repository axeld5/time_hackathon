"""
FastAPI backend consumed by the Next.js frontend. Routes and JSON shapes: CONTRACTS.md.

    bp serve [--port 8000] [--host 127.0.0.1]

Handlers are sync (FastAPI threadpool); chDB access is serialised by `db.LOCK`. While a job has
released the DB for a subprocess (see jobs.py), DB-backed routes answer 503; /api/jobs/* never
touches the DB so the frontend can keep polling.
"""

from __future__ import annotations

import argparse
from contextlib import asynccontextmanager
from datetime import date

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .. import config, db, refdata
from ..prescribe import approvals
from . import jobs, views


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        db.init_schema()
    except Exception as e:  # noqa: BLE001 - surface at first request instead of refusing to boot
        print(f"[api] init_schema: {e}")
    yield


app = FastAPI(title="BiscuitPilot API", version="0.1.0", lifespan=lifespan,
              description="Forecast, then prescribe. " + config.DISCLAIMER + " Nothing is ordered without approval.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_methods=["*"],
    allow_headers=["*"],
)


def db_available() -> None:
    if jobs.DB_RELEASED.is_set():
        raise HTTPException(503, "Database temporarily released for a running job; retry in a moment.")


api = APIRouter(prefix="/api")
dbr = APIRouter(prefix="/api", dependencies=[Depends(db_available)])


class DecisionBody(BaseModel):
    decided_by: str = Field(min_length=1)
    comment: str = ""


class ModifyBody(DecisionBody):
    qty: float = Field(gt=0)


class VariableBody(BaseModel):
    target: str
    name: str = Field(min_length=1)


class DiscoverBody(BaseModel):
    query: str = Field(min_length=1)


# --------------------------------------------------------------------------- reads
@dbr.get("/overview")
def get_overview():
    return views.clean(views.overview(views.Snapshot()))


@dbr.get("/demand")
def get_demand():
    return views.clean(views.demand(views.Snapshot()))


@dbr.get("/materials")
def get_materials():
    return views.clean(views.materials(views.Snapshot()))


@dbr.get("/materials/{material_id}")
def get_material(material_id: str):
    if material_id not in refdata.materials_by_id():
        raise HTTPException(404, f"unknown material: {material_id}")
    return views.clean(views.material_detail(views.Snapshot(), material_id))


@dbr.get("/suppliers")
def get_suppliers():
    return views.clean(views.suppliers(views.Snapshot()))


@dbr.get("/proposals")
def get_proposals(status: str = Query("all", pattern="^(pending|approved|rejected|modified|all)$")):
    return views.clean(views.proposals(status))


@dbr.get("/backtest")
def get_backtest(decision: date | None = Query(None, description="backtest window (first month, YYYY-MM-01); "
                                                                 "default: the frozen holdout")):
    return views.clean(views.backtest(decision))


@dbr.get("/experiments")
def get_experiments():
    return views.clean(views.experiments())


# --------------------------------------------------------------------------- human decisions
def _decide(proposal_id: str, status: str, body: DecisionBody, qty: float | None = None):
    try:
        return views.clean(approvals.decide(proposal_id, status, body.decided_by, body.comment, qty))
    except approvals.ProposalNotFound:
        raise HTTPException(404, f"unknown proposal: {proposal_id}")
    except approvals.AlreadyExecutedError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@dbr.post("/proposals/{proposal_id}/approve")
def approve(proposal_id: str, body: DecisionBody):
    return _decide(proposal_id, "approved", body)


@dbr.post("/proposals/{proposal_id}/modify")
def modify(proposal_id: str, body: ModifyBody):
    return _decide(proposal_id, "modified", body, body.qty)


@dbr.post("/proposals/{proposal_id}/reject")
def reject(proposal_id: str, body: DecisionBody):
    return _decide(proposal_id, "rejected", body)


@dbr.post("/proposals/{proposal_id}/execute")
def execute(proposal_id: str):
    try:
        res = approvals.execute(proposal_id)
    except approvals.ProposalNotFound:
        raise HTTPException(404, f"unknown proposal: {proposal_id}")
    except approvals.NotApprovedError as e:
        raise HTTPException(409, str(e))
    return {"po_id": res["po_id"], "status": res["status"]}


# --------------------------------------------------------------------------- jobs
@dbr.post("/variables")
def post_variable(body: VariableBody):
    if body.target not in config.TARGETS:
        raise HTTPException(422, f"unknown target: {body.target}")
    return {"job_id": jobs.submit("variables", jobs.reintegrate_variable, body.target, body.name)}


@api.post("/discover")
def post_discover(body: DiscoverBody):
    return {"job_id": jobs.submit("discover", jobs.discover, body.query)}


@api.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, f"unknown job: {job_id}")
    return job


@api.get("/health")
def health():
    return {"status": "ok", "database": config.DATABASE, "storage": db.STORAGE, "db_released": jobs.DB_RELEASED.is_set()}


app.include_router(dbr)
app.include_router(api)


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "serve":
        argv = argv[1:]
    ap = argparse.ArgumentParser(prog="bp serve", description="Start the FastAPI backend")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)
    import uvicorn

    print(f"BiscuitPilot API on http://{a.host}:{a.port}/api  (database {config.DATABASE}, storage {db.STORAGE})")
    uvicorn.run(app, host=a.host, port=a.port, log_level="info")
    return 0
