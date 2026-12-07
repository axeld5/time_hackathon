"""
Human-in-the-loop gate. Nothing reaches the `purchase_orders` outbox without a human decision.

- decide(proposal_id, status, decided_by, comment="", qty_override=None)
      status approved | rejected | modified (modified requires qty_override > 0).
      Appends a row to `decisions` (full history, latest decision wins). Refused once the proposal is executed.
      The legacy `approvals` table (migrated into `decisions` by 0006) is no longer written.
- execute(proposal_id)
      Raises NotApprovedError unless the latest decision is approved/modified. Writes ONE
      `purchase_orders` row (status 'outbox', qty = qty_override if modified). Idempotent: the PO id
      is derived from the proposal id and a second call returns the existing PO. Nothing is sent.

Read-after-write: on ClickHouse Cloud a read may hit a replica that has not seen the insert yet, so
every read of the decision state (`get_row`, `proposals_df`) runs inside `db.fresh_reads()`: the row
`decide` returns shows the new state, an `execute` right after an approval sees that approval, and so
does any GET after the POST, whichever API process or database replica serves it.

Every decision / execution is recorded as a Langfuse span (who, what), attached to the trace of the
proposal's explanation when there is one (so the trace shows LLM reasoning + human decision).

CLI:  bp approve <proposal_id> --status approved|rejected|modified --by NAME [--qty X] [--comment ...]
      bp approve execute <proposal_id>
      bp approve list [--status pending|approved|rejected|modified|all] [--all-runs]
"""

from __future__ import annotations

import argparse
import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd

from .. import db, refdata, tracing

STATUSES = ("approved", "rejected", "modified")


class NotApprovedError(Exception):
    """execute() called on a proposal whose latest decision is not approved/modified."""


class ProposalNotFound(KeyError):
    pass


class AlreadyExecutedError(Exception):
    """A decision on a proposal that already has a purchase order in the outbox."""


# --------------------------------------------------------------------------- reads
_SELECT = """
SELECT p.proposal_id AS proposal_id, p.run_id AS run_id, p.material_id AS material_id,
       p.supplier_id AS supplier_id, p.order_period AS order_period, p.delivery_period AS delivery_period,
       p.qty AS qty, p.expected_unit_price AS expected_unit_price, p.expected_cost AS expected_cost,
       p.reason_code AS reason_code, p.explanation AS explanation,
       p.langfuse_trace_id AS langfuse_trace_id, p.created_at AS created_at,
       p.events AS events, p.event_adjusted AS event_adjusted,
       a.a_status AS decision, a.a_qty AS qty_override, a.a_by AS decided_by,
       a.a_comment AS comment, a.a_at AS decided_at, a.a_id AS decision_id, po.po_id AS po_id
FROM {db}.procurement_proposals AS p FINAL
LEFT JOIN (
    SELECT proposal_id, argMax(status, decided_at) AS a_status, argMax(qty_override, decided_at) AS a_qty,
           argMax(decided_by, decided_at) AS a_by, argMax(comment, decided_at) AS a_comment,
           max(decided_at) AS a_at, argMax(decision_id, decided_at) AS a_id
    FROM {db}.decisions GROUP BY proposal_id
) AS a ON a.proposal_id = p.proposal_id
LEFT JOIN (
    SELECT proposal_id, any(po_id) AS po_id FROM {db}.purchase_orders FINAL GROUP BY proposal_id
) AS po ON po.proposal_id = p.proposal_id
"""


def _norm(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    for c in ("order_period", "delivery_period"):
        df[c] = pd.to_datetime(df[c]).dt.date
    df["status"] = df["decision"].fillna("").replace("", "pending")
    # object dtype on purpose: pandas 3 string columns turn None into NaN (truthy)
    df["po_id"] = pd.Series(
        [p if isinstance(p, str) and p else None for p in df["po_id"]], index=df.index, dtype=object
    )
    df.loc[df["status"] != "modified", "qty_override"] = None
    return df


def latest_run_id() -> str | None:
    rid = db.command("SELECT argMax(run_id, created_at) FROM {db}.procurement_proposals")
    return str(rid) if rid not in (None, "") else None


def proposals_df(status: str = "all", material_id: str | None = None, all_runs: bool = False) -> pd.DataFrame:
    """Proposals of the latest `bp propose` run (or all runs) with their current status."""
    where, params = [], {}
    if not all_runs:
        rid = latest_run_id()
        if not rid:
            return pd.DataFrame()
        where.append("p.run_id = {rid:String}")
        params["rid"] = rid
    if material_id:
        where.append("p.material_id = {mid:String}")
        params["mid"] = material_id
    sql = (
        _SELECT
        + (" WHERE " + " AND ".join(where) if where else "")
        + " ORDER BY p.order_period, p.material_id, p.supplier_id"
    )
    with db.fresh_reads():  # decisions and orders written a moment ago (see the module docstring)
        df = _norm(db.query_df(sql, params))
    if len(df) and status and status != "all":
        df = df[df["status"] == status]
    return df


def get_row(proposal_id: str) -> dict:
    with db.fresh_reads():  # decisions and orders written a moment ago (see the module docstring)
        df = _norm(db.query_df(_SELECT + " WHERE p.proposal_id = {pid:String}", {"pid": proposal_id}))
    if df.empty:
        raise ProposalNotFound(proposal_id)
    return df.iloc[0].to_dict()


def safe_trace_url(trace_id: str | None) -> str | None:
    try:
        return tracing.trace_url(trace_id) if trace_id else None
    except Exception:  # noqa: BLE001 - Langfuse unreachable must not break reads
        return None


def _num(x):
    return None if x is None or (isinstance(x, float) and pd.isna(x)) else float(x)


def to_api(row: dict, suppliers: dict[str, refdata.Supplier] | None = None) -> dict:
    """Row -> `Proposal` JSON (api/schemas.py). Pass `suppliers` (refdata.suppliers_by_id()) when
    converting many rows: otherwise each row reads the suppliers table."""
    m = refdata.materials_by_id().get(row["material_id"])
    s = (suppliers if suppliers is not None else refdata.suppliers_by_id()).get(row["supplier_id"])
    return {
        "proposal_id": row["proposal_id"],
        "material_id": row["material_id"],
        "material_name": m.name if m else row["material_id"],
        "unit": m.unit if m else "",
        "supplier_id": row["supplier_id"],
        "supplier_name": s.name if s else row["supplier_id"],
        "order_period": row["order_period"].isoformat(),
        "delivery_period": row["delivery_period"].isoformat(),
        "qty": round(float(row["qty"]), 2),
        "expected_unit_price": round(float(row["expected_unit_price"]), 4),
        "expected_cost": round(float(row["expected_cost"]), 2),
        "reason_code": row["reason_code"],
        "explanation": row["explanation"],
        "status": row["status"],
        "qty_override": _num(row.get("qty_override")),
        "langfuse_url": safe_trace_url(row.get("langfuse_trace_id")),
        "po_id": row.get("po_id") or None,
        "event_adjusted": bool(row.get("event_adjusted") or 0),
        "events": _events(row.get("events")),
    }


def _events(raw) -> list[dict]:
    """Applied event-overlay signals of a proposal: [{name, source_url, announced_on, ...}] (additive)."""
    if not isinstance(raw, str) or not raw:
        return []
    try:
        import json

        return [
            {k: e.get(k) for k in ("name", "source_url", "announced_on", "effect", "magnitude", "supplier_ids")}
            for e in json.loads(raw)
        ]
    except ValueError:
        return []


def get_proposal(proposal_id: str) -> dict:
    return to_api(get_row(proposal_id))


def to_api_rows(df: pd.DataFrame) -> list[dict]:
    """Every row of a proposals frame -> `Proposal` JSON (one suppliers read)."""
    if df.empty:
        return []
    suppliers = refdata.suppliers_by_id()
    return [to_api(r, suppliers) for r in df.to_dict("records")]


# --------------------------------------------------------------------------- tracing
def _trace_span(name: str, row: dict, input: dict, output: dict) -> None:
    """Record a human action as a Langfuse span on the proposal's trace (or a new one)."""
    try:
        lf = tracing.langfuse()
        tid = row.get("langfuse_trace_id") or None
        kw = {"trace_context": {"trace_id": tid}} if tid else {}
        with tracing.session(
            row.get("run_id") or "approvals",
            trace_name=f"{name}-{row['proposal_id']}",
            tags=["approval", name, row["material_id"]],
        ):
            with lf.start_as_current_observation(
                as_type="span",
                name=f"{name}:{row['proposal_id']}",
                input=input,
                output=output,
                metadata={"material_id": row["material_id"], "supplier_id": row["supplier_id"]},
                **kw,
            ):
                pass
        lf.flush()
    except Exception as e:  # noqa: BLE001 - tracing must never block a human decision
        print(f"[approvals] Langfuse unavailable: {e}")


# --------------------------------------------------------------------------- writes
def decide(
    proposal_id: str, status: str, decided_by: str, comment: str = "", qty_override: float | None = None
) -> dict:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if not decided_by or not str(decided_by).strip():
        raise ValueError("decided_by is required")
    if status == "modified":
        if qty_override is None or float(qty_override) <= 0:
            raise ValueError("a modification requires a quantity (qty_override > 0)")
        qty_override = float(qty_override)
    else:
        qty_override = None
    row = get_row(proposal_id)  # fresh: an order placed a moment ago must block this decision
    if row.get("po_id"):
        raise AlreadyExecutedError(f"proposal {proposal_id} already executed ({row['po_id']})")
    now = datetime.now(timezone.utc)
    last = row.get("decided_at")
    if last is not None and not pd.isna(last):
        last = pd.Timestamp(last).tz_localize("UTC") if pd.Timestamp(last).tzinfo is None else pd.Timestamp(last)
        if now <= last:
            now = (last + timedelta(milliseconds=1)).to_pydatetime()
    db.insert_df(
        "decisions",
        pd.DataFrame(
            [
                {
                    "decision_id": "D-" + uuid.uuid4().hex,
                    "proposal_id": proposal_id,
                    "status": status,
                    "qty_override": qty_override,
                    "decided_by": str(decided_by).strip(),
                    "comment": comment or "",
                    "decided_at": now,
                }
            ]
        ).astype({"qty_override": "Float64"}),
    )
    _trace_span(
        "decision",
        row,
        input={
            "proposal_id": proposal_id,
            "decided_by": decided_by,
            "status": status,
            "qty_override": qty_override,
            "comment": comment,
            "proposal": {
                "material_id": row["material_id"],
                "supplier_id": row["supplier_id"],
                "qty": float(row["qty"]),
                "order_period": str(row["order_period"]),
            },
        },
        output={"status": status},
    )
    return get_proposal(proposal_id)


def po_id_for(proposal_id: str) -> str:
    return "PO-" + proposal_id.removeprefix("P-")


def execute(proposal_id: str) -> dict:
    row = get_row(proposal_id)  # fresh: the approval may have been written a moment ago, by another API replica
    if row.get("po_id"):
        return {"po_id": row["po_id"], "status": "outbox", "proposal_id": proposal_id, "created": False}
    if row["status"] not in ("approved", "modified"):
        raise NotApprovedError(f"proposal {proposal_id} is not approved (status: {row['status']})")
    qty = float(row["qty_override"]) if row["status"] == "modified" else float(row["qty"])
    po = {
        "po_id": po_id_for(proposal_id),
        "proposal_id": proposal_id,
        "supplier_id": row["supplier_id"],
        "material_id": row["material_id"],
        "qty": qty,
        "order_period": row["order_period"],
        "status": "outbox",
        "created_at": datetime.now(timezone.utc),
    }
    db.insert_df("purchase_orders", pd.DataFrame([po]))
    _trace_span(
        "execute",
        row,
        input={"proposal_id": proposal_id, "approved_by": row.get("decided_by"), "decision": row["status"]},
        output={
            "po_id": po["po_id"],
            "qty": qty,
            "status": "outbox",
            "note": "written to the outbox, nothing is sent to the supplier",
        },
    )
    return {"po_id": po["po_id"], "status": "outbox", "proposal_id": proposal_id, "qty": qty, "created": True}


def outbox() -> pd.DataFrame:
    return db.query_df("SELECT * FROM {db}.purchase_orders FINAL ORDER BY created_at")


# --------------------------------------------------------------------------- CLI
def _print_list(status: str, all_runs: bool) -> None:
    df = proposals_df(status, all_runs=all_runs)
    if df.empty:
        print("No proposal.")
        return
    mats = refdata.materials_by_id()
    for r in df.itertuples():
        unit = mats[r.material_id].unit if r.material_id in mats else ""
        q = f"{r.qty:,.0f}" + (f" -> {r.qty_override:,.0f}" if r.status == "modified" else "")
        po = f"  [{r.po_id}]" if r.po_id else ""
        print(
            f"{r.proposal_id}  {r.status:<9} {r.material_id:<20} {r.supplier_id:<26} {q} {unit:<4} "
            f"order {r.order_period}  delivery {r.delivery_period}  EUR {r.expected_cost:>10,.0f}  {r.reason_code}{po}"
        )


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "approve":
        argv = argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.split("CLI:")[1])
        return 0
    db.init_schema()
    if argv[0] == "list":
        ap = argparse.ArgumentParser(prog="bp approve list")
        ap.add_argument("--status", default="all")
        ap.add_argument("--all-runs", action="store_true")
        a = ap.parse_args(argv[1:])
        _print_list(a.status, a.all_runs)
        return 0
    if argv[0] == "execute":
        ap = argparse.ArgumentParser(prog="bp approve execute")
        ap.add_argument("proposal_id")
        a = ap.parse_args(argv[1:])
        try:
            res = execute(a.proposal_id)
        except NotApprovedError as e:
            print(f"Refused: {e}")
            return 1
        print(f"{res['po_id']} -> outbox{'' if res.get('created') else ' (already there)'}")
        print(outbox().to_string(index=False))
        return 0
    ap = argparse.ArgumentParser(prog="bp approve")
    ap.add_argument("proposal_id")
    ap.add_argument("--status", required=True, choices=STATUSES)
    ap.add_argument("--by", required=True, dest="decided_by")
    ap.add_argument("--qty", type=float, default=None)
    ap.add_argument("--comment", default="")
    a = ap.parse_args(argv)
    try:
        p = decide(a.proposal_id, a.status, a.decided_by, a.comment, a.qty)
    except (ValueError, ProposalNotFound, AlreadyExecutedError) as e:
        print(f"Error: {e}")
        return 1
    print(
        f"{p['proposal_id']}: {p['status']} by {a.decided_by}"
        + (f" (qty {p['qty_override']:,.0f})" if p["qty_override"] else "")
    )
    return 0
