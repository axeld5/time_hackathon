"""
Read-only smoke and latency check of a deployed BiscuitPilot API (stdlib only: runs anywhere).

    make prod-check BASE=https://biscuitpilot-api-production.up.railway.app
    python3 scripts/prod_check.py --base http://127.0.0.1:8010 [--storage cloud] [--schema-version 6]

1. /api/health: status ok, the expected storage, and the schema version of the repo's latest migration.
2. Every GET route, one at a time (cold, then timed).
3. The Control Tower page-load burst, every request in parallel, twice (cold, then warm). Ids are
   resolved first, so the burst is the parallel lower bound of what the browser does.
   - "fan-out": the current UI (`useLiveSignals` reads /materials/{id} for every at-risk material).
   - "live-signals": one GET /api/live-signals instead, when the API has it.

Only GET requests are sent: safe against prod. Exit code 1 if a check fails.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

MIGRATIONS = Path(__file__).resolve().parents[1] / "backend" / "biscuitpilot" / "migrations"
TIMEOUT_S = 120


@dataclass
class Hit:
    path: str
    status: int
    seconds: float
    body: object = None
    error: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


def get(base: str, path: str) -> Hit:
    req = urllib.request.Request(base + path, headers={"Accept": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            raw, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    except (urllib.error.URLError, TimeoutError) as e:
        return Hit(path, 0, time.perf_counter() - t0, error=str(e))
    dt = time.perf_counter() - t0
    try:
        return Hit(path, status, dt, json.loads(raw) if raw else None)
    except ValueError:
        return Hit(path, status, dt, error=f"non-JSON body: {raw[:80]!r}")


def latest_migration() -> int | None:
    versions = [int(m.group(1)) for f in MIGRATIONS.glob("*.sql") if (m := re.match(r"(\d{4})_", f.name))]
    return max(versions, default=None)


def burst(base: str, paths: list[str]) -> tuple[float, list[Hit]]:
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(paths)) as pool:
        hits = list(pool.map(lambda p: get(base, p), paths))
    return time.perf_counter() - t0, hits


def row(h: Hit) -> str:
    flag = "ok " if h.ok else "ERR"
    return f"  {flag} {h.status:>3} {h.seconds * 1000:>8.0f} ms  {h.path}" + (f"  ({h.error})" if h.error else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="prod_check", description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", required=True, help="API origin, e.g. https://biscuitpilot-api-production.up.railway.app")
    ap.add_argument("--storage", default="cloud", help="expected /api/health storage (default cloud)")
    ap.add_argument("--schema-version", type=int, default=latest_migration(), help="expected schema version")
    a = ap.parse_args(argv)
    base = a.base.rstrip("/")
    failures: list[str] = []

    print(f"== {base}")
    health = get(base, "/api/health")
    print(row(health))
    hb = health.body if isinstance(health.body, dict) else {}
    print(f"     storage={hb.get('storage')} schema_version={hb.get('schema_version')} database={hb.get('database')}")
    if not health.ok or hb.get("status") != "ok":
        failures.append("health is not ok")
    if hb.get("storage") != a.storage:
        failures.append(f"storage {hb.get('storage')!r} != expected {a.storage!r}")
    if a.schema_version is not None and hb.get("schema_version") != a.schema_version:
        failures.append(f"schema_version {hb.get('schema_version')} != expected {a.schema_version}")

    # ---- resolve the ids the routes need
    companies = get(base, "/api/companies").body or {}
    company = (companies.get("items") or [{}])[0].get("company_id") if isinstance(companies, dict) else None
    c = f"/api/companies/{urllib.parse.quote(company)}" if company else None
    plans = get(base, f"{c}/plans").body if c else {}
    plan = ((plans or {}).get("items") or [{}])[0].get("plan_id") if isinstance(plans, dict) else None
    materials = get(base, "/api/materials").body
    materials = materials if isinstance(materials, list) else []
    at_risk = [m["material_id"] for m in materials if m.get("risk") != "low"]
    first_material = materials[0]["material_id"] if materials else None
    has_live = get(base, "/api/live-signals").status != 404
    print(f"     company={company} plan={plan} materials={len(materials)} at_risk={len(at_risk)} live-signals={has_live}")

    # ---- every GET route, sequentially
    legacy = ["/api/overview", "/api/demand", "/api/materials", "/api/suppliers", "/api/proposals?status=all"]
    legacy += ["/api/backtest", "/api/experiments"]
    legacy += [f"/api/materials/{first_material}"] if first_material else []
    legacy += ["/api/live-signals"] if has_live else []
    scoped = []
    if c:
        scoped = [c, f"{c}/sites", f"{c}/products?kind=material", f"{c}/suppliers", f"{c}/plans"]
        scoped += [f"{c}/forecast-runs", f"{c}/backtests", f"{c}/experiments", f"{c}/purchase-orders"]
        if plan:
            p = urllib.parse.quote(plan)
            scoped += [f"{c}/plans/{p}", f"{c}/plans/{p}/requirements", f"{c}/plans/{p}/inventory-projections"]
            scoped += [f"{c}/plans/{p}/risks", f"{c}/proposals?plan_id={p}"]
    print("\n-- GET routes, one at a time")
    for path in legacy + scoped:
        h = get(base, path)
        print(row(h))
        if not h.ok:
            failures.append(f"{path} -> {h.status} {h.error}")

    # ---- the Control Tower page load, in parallel
    tower = ["/api/companies", "/api/materials", "/api/proposals?status=all"]
    if c:
        tower += [f"{c}/plans?limit=200", f"{c}/products?kind=material&limit=200", f"{c}/suppliers?limit=200"]
        if plan:
            p = urllib.parse.quote(plan)
            tower += [f"{c}/plans/{p}/inventory-projections?limit=200", f"{c}/plans/{p}/risks?limit=200"]
            tower += [f"{c}/proposals?plan_id={p}&limit=200"]
    variants = {"fan-out": tower + [f"/api/materials/{m}" for m in at_risk]}
    if has_live:
        variants["live-signals"] = tower + ["/api/live-signals"]
    for name, paths in variants.items():
        for run in ("cold", "warm"):
            wall, hits = burst(base, paths)
            slowest = max(hits, key=lambda h: h.seconds)
            bad = [h for h in hits if not h.ok]
            print(
                f"\n-- Control Tower burst ({name}, {run}): {len(paths)} requests in parallel, "
                f"wall {wall:.2f} s, slowest {slowest.seconds:.2f} s {slowest.path}"
                + (f", {len(bad)} failed" if bad else "")
            )
            for h in bad:
                print(row(h))
                failures.append(f"burst {name}: {h.path} -> {h.status} {h.error}")

    print()
    if failures:
        print("FAILED:\n  " + "\n  ".join(dict.fromkeys(failures)))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
