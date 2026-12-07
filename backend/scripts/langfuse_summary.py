#!/usr/bin/env python3
"""
Rebuild what the Vibe tuning agent did, and why, from Langfuse alone (no database access).

    python3 backend/scripts/langfuse_summary.py                       # today's runs (UTC)
    python3 backend/scripts/langfuse_summary.py --date 2026-12-05
    python3 backend/scripts/langfuse_summary.py --from 2026-12-05T12:00:00Z --to 2026-12-05T14:00:00Z
    python3 backend/scripts/langfuse_summary.py --trace-id 5a126ea1d9c909e7f4dbb300d6c4c064   # only these tuner runs

Every `bp tune` is a Langfuse trace named `vibe-tuner:<target>` (root observation of type AGENT) in its own
session (`tune-<target>-...`). The same session holds the traces of every `bp experiment` (span
`experiment:<target>`: input vars/note, output scores per fold), the `bp freeze` (span `freeze:<target>`:
input vars/why) and the H-agent calls (`h-agent discover`, `h-agent fetch-series`). The tuner trace holds
Vibe's reasoning, its tool calls (`file_system.bash` with the `./bp ...` command and its output) and its
messages. This script lists the tuner roots in the time range, pulls each session with the public API
`GET /api/public/v2/observations` (the v1 list endpoints are gone), and writes a Markdown report.

Standard library only (runs with any python3). Reads LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY /
LANGFUSE_BASE_URL from the environment or the repo-root .env. Optional cross-check against
reports/frozen_configs.csv (built from the database by `bp variables-report`).
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGETS = ("demand", "price", "volume")
TUNER_PREFIX = "vibe-tuner:"
BP_RE = re.compile(r"\./bp\s+(vars|search-vars|experiment|ablate|history|freeze|discover|fetch-series)\b")
ABLATION_NOTE = "ablation:"  # note of the experiments `./bp ablate` runs (tuner/cli.py)


# --------------------------------------------------------------------------- Langfuse API
def load_env() -> None:
    path = Path(os.environ.get("BP_ENV_FILE", REPO_ROOT / ".env"))
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class Langfuse:
    def __init__(self) -> None:
        load_env()
        self.base = (
            os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST") or "https://cloud.langfuse.com"
        ).rstrip("/")
        pk, sk = os.environ.get("LANGFUSE_PUBLIC_KEY"), os.environ.get("LANGFUSE_SECRET_KEY")
        if not pk or not sk:
            sys.exit("LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY missing (env or repo-root .env)")
        self._auth = "Basic " + base64.b64encode(f"{pk}:{sk}".encode()).decode()

    def _get(self, path: str, params: dict) -> dict:
        url = f"{self.base}{path}?{urllib.parse.urlencode(params)}"
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"Authorization": self._auth})
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                    time.sleep(2**attempt)
                    continue
                raise SystemExit(f"Langfuse API {e.code} on {path}: {e.read().decode()[:300]}") from e
            except urllib.error.URLError:
                if attempt == 4:
                    raise
                time.sleep(2**attempt)
        raise RuntimeError("unreachable")

    def observations(self, **params) -> list[dict]:
        """All pages of GET /api/public/v2/observations (cursor pagination)."""
        params.setdefault("limit", 1000)
        params.setdefault("fields", "core,basic,io,metadata")
        out, cursor = [], None
        while True:
            page = self._get("/api/public/v2/observations", {**params, **({"cursor": cursor} if cursor else {})})
            data = page.get("data") or []
            out += data
            cursor = (page.get("meta") or {}).get("cursor")
            if not cursor or not data:
                return out

    def trace_url(self, project: str, trace_id: str) -> str:
        return f"{self.base}/project/{project}/traces/{trace_id}"

    def session_url(self, project: str, session_id: str) -> str:
        return f"{self.base}/project/{project}/sessions/{urllib.parse.quote(session_id)}"


def collect(lf: Langfuse, t0: str, t1: str, trace_ids: list[str]) -> dict:
    """Raw observations: tuner roots in [t0, t1) (or the given tuner traces), their sessions, and H-agent
    roots in the range (to list those launched outside a tuning session)."""
    agents = lf.observations(type="AGENT", fromStartTime=t0, toStartTime=t1, fields="core,basic")
    roots = [o for o in agents if o["name"].startswith(TUNER_PREFIX)]
    if trace_ids:
        known = {o["traceId"] for o in roots}
        for tid in trace_ids:
            if tid not in known:
                roots += [
                    o
                    for o in lf.observations(traceId=tid, type="AGENT", fields="core,basic")
                    if o["name"].startswith(TUNER_PREFIX)
                ]
        roots = [o for o in roots if o["traceId"] in set(trace_ids)]
    sessions = {}
    for sid in sorted({o["sessionId"] for o in roots if o.get("sessionId")}):
        sessions[sid] = lf.observations(sessionId=sid)
    return {
        "range": [t0, t1],
        "base_url": lf.base,
        "roots": roots,
        "sessions": sessions,
        "h_roots": [o for o in agents if o["name"].startswith("h-agent")],
    }


# --------------------------------------------------------------------------- parsing
def J(x):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except (json.JSONDecodeError, ValueError):
            return x
    return x


def ts(o: dict, key: str = "startTime") -> datetime:
    return datetime.fromisoformat(o[key].replace("Z", "+00:00"))


def clean_md(md: dict | None) -> dict:
    return {k: v for k, v in (md or {}).items() if not k.startswith(("scope.", "resourceAttributes."))}


def bp_segments(command: str) -> list[tuple[str, str]]:
    """(subcommand, argument text) for each `./bp <sub> ...` in a shell command; `for x in a b; do ... $x`
    loops are rendered as `{a,b}`."""
    loops = dict(re.findall(r"for\s+(\w+)\s+in\s+(.+?);\s*do", command))
    out = []
    for m in BP_RE.finditer(command):
        rest = command[m.end() :]
        stop = re.search(r"(?<!\\);|\|(?!\|)|&&|\n|\bdone\b", rest)
        args = rest[: stop.start()] if stop else rest
        for var, words in loops.items():
            items = [w.strip("\"'") for w in re.findall(r"\"[^\"]*\"|'[^']*'|\S+", words)]
            args = re.sub(rf"\"?\${var}\b\"?", "{" + ",".join(items) + "}", args)
        out.append((m.group(1), " ".join(args.split())))
    return out


def arg(args: str, name: str) -> str | None:
    m = re.search(rf"--{name}[ =](\"(?:[^\"\\]|\\.)*\"|'[^']*'|\S+)", args)
    return m.group(1).strip("\"'") if m else None


def json_lines(output) -> list[dict]:
    """The JSON objects printed by `./bp` commands in a tool output. Since the tuning loop every line carries
    `event` (`result` | `error` | `progress`); older runs printed one bare object per command."""
    text = output if isinstance(output, str) else json.dumps(output)
    return [o for o in (J(line.strip()) for line in text.splitlines() if line.strip()) if isinstance(o, dict)]


def ablations(output) -> list[dict]:
    """The `./bp ablate` results of a tool output: {vars, score, keep, drop, metric}."""
    return [
        {
            "vars": (o.get("full") or {}).get("vars") or [],
            "score": (o.get("full") or {}).get("score"),
            "keep": o.get("keep") or [],
            "drop": o.get("drop") or [],
            "metric": o.get("metric"),
        }
        for o in json_lines(output)
        if o.get("event", "result") == "result" and isinstance(o.get("ablation"), list)
    ]


def candidate_names(output) -> list[str]:
    """Variable names printed by `./bp vars` / `./bp search-vars` (JSON lines, bare objects or jq-compacted rows)."""
    text = output if isinstance(output, str) else json.dumps(output)
    names = []
    for line in text.splitlines():
        line = line.strip()
        if not line or '"run_id"' in line or "langfuse_url" in line or '"frozen"' in line or '"ablation"' in line:
            continue
        obj = J(line)
        if isinstance(obj, dict) and obj.get("event") in ("error", "progress"):
            continue
        if isinstance(obj, dict) and isinstance(obj.get("candidates"), list):
            names += [c.get("name") for c in obj["candidates"] if isinstance(c, dict)]
        elif isinstance(obj, dict) and isinstance(obj.get("variables"), list):  # `./bp vars` since the loop
            names += [c.get("name") for c in obj["variables"] if isinstance(c, dict)]
        elif isinstance(obj, list) and obj and isinstance(obj[0], dict):
            names += [c.get("name") for c in obj if isinstance(c, dict)]
        elif isinstance(obj, list) and obj and isinstance(obj[0], str):
            names.append(obj[0])
        else:
            names += re.findall(r'"name"\s*:\s*"([^"]+)"', line)
    return [n for n in dict.fromkeys(names) if n]


def parse_run(root: dict, obs: list[dict], lf_base: str) -> dict:
    target = root["name"][len(TUNER_PREFIX) :]
    start, end = ts(root), ts(root, "endTime") if root.get("endTime") else ts(root)
    window = [o for o in obs if start - timedelta(seconds=5) <= ts(o) <= end + timedelta(minutes=2)]
    window.sort(key=lambda o: o["startTime"])
    tuner = [o for o in window if o["traceId"] == root["traceId"]]
    full_root = next((o for o in tuner if o["id"] == root["id"]), root)
    md = clean_md(full_root.get("metadata"))
    metric = md.get("metric") or "wape"  # runs before `--metric` existed tuned on WAPE
    run = {
        "target": target,
        "trace_id": root["traceId"],
        "session_id": root.get("sessionId"),
        "project": root["projectId"],
        "start": start,
        "end": end,
        "metric": metric,
        "min_gain": float(md["min_gain"]) if md.get("min_gain") is not None else None,
        "database": md.get("database", "?"),
        "outcome": md.get("outcome"),
        "exit_reason": md.get("exit_reason") or md.get("outcome"),  # exit_reason: runs of the tuning loop
        "cost_usd": md.get("cost_usd"),
        "exit_code": md.get("exit_code"),
        "steps": md.get("steps"),
        "workdir": md.get("workdir", ""),
        "final_answer": J(full_root.get("output")) or "",
        "audit": next((o.get("statusMessage") for o in tuner if o["name"] == "tool-access-audit"), None),
        "experiments": [],
        "freezes": [],
        "ablations": [],
        "h_calls": [],
        "tools": [],
        "trail": [],
        "searches": [],
        "shown": [],
        "messages": [],
    }
    # --- Vibe's own trace: reasoning, tool calls, messages
    h_cmds = defaultdict(list)
    for o in tuner:
        if o["name"] == "reasoning":
            run["trail"].append(("reasoning", o["startTime"], J(o.get("output")) or ""))
        elif o["type"] == "GENERATION":
            run["messages"].append(J(o.get("output")) or "")
        elif o["type"] == "TOOL":
            inp, out = J(o.get("input")) or {}, J(o.get("output"))
            cmd = inp.get("command", "") if isinstance(inp, dict) else str(inp)
            segs = bp_segments(cmd) if cmd else []
            ok = o.get("level") == "DEFAULT" and o.get("statusMessage") in (None, "", "completed")
            run["tools"].append({"time": o["startTime"], "name": o["name"], "segments": segs, "ok": ok})
            label = "; ".join(f"bp {s} {a}".strip() for s, a in segs) or o["name"]
            run["trail"].append(("tool", o["startTime"], label))
            if any(s == "ablate" for s, _ in segs):
                run["ablations"] += [{**a, "time": o["startTime"]} for a in ablations(out)]
            if any(s in ("vars", "search-vars") for s, _ in segs):
                run["searches"] += [(s, a) for s, a in segs if s in ("vars", "search-vars")]
                run["shown"] += candidate_names(out if isinstance(out, str) else json.dumps(out))
            for s, a in segs:
                if s in ("discover", "fetch-series"):
                    h_cmds[s].append({"query": arg(a, "query"), "args": a, "tool_output": out})
    run["shown"] = list(dict.fromkeys(run["shown"]))
    # --- experiment / freeze traces of the same session
    for o in window:
        if o["name"] == f"experiment:{target}":
            i, out = J(o.get("input")) or {}, J(o.get("output")) or {}
            e = {
                "time": o["startTime"],
                "trace_id": o["traceId"],
                "vars": list(i.get("vars") or []),
                "note": i.get("note", ""),
                "error": not out,
            }
            if out:
                m = out.get("metric") or metric
                base = out.get("baseline_history_only") or {"wape": out.get("baseline_wape_history_only")}
                e.update(
                    {
                        "run_id": out.get("run_id"),
                        "score": out.get("score", out.get(f"mean_{m}")),
                        "wape": out.get("mean_wape"),
                        "wql": out.get("mean_wql"),
                        "mase": out.get("mean_mase"),
                        "baseline": base,
                        "delta": out.get("delta_vs_baseline")
                        if out.get("metric")
                        else (
                            None
                            if base.get(m) is None or out.get(f"mean_{m}") is None
                            else round(out[f"mean_{m}"] - base[m], 4)
                        ),
                        "deltas": out.get("deltas_vs_baseline") or {"wape": out.get("delta_vs_baseline")},
                        "folds": [f.get("fold") for f in out.get("per_fold", [])],
                        "per_fold": [f.get(m) for f in out.get("per_fold", [])],
                    }
                )
            run["experiments"].append(e)
        elif o["name"] == f"freeze:{target}":
            i, out = J(o.get("input")) or {}, J(o.get("output")) or {}
            run["freezes"].append(
                {
                    "time": o["startTime"],
                    "trace_id": o["traceId"],
                    "vars": list(i.get("vars") or []),
                    "why": i.get("why", ""),
                    "output": out,
                }
            )
        elif o["name"].startswith("h-agent") and o.get("parentObservationId") is None:
            kind = o["name"].split(" ", 1)[1]
            out = J(o.get("output")) or {}
            call = {
                "kind": kind,
                "time": o["startTime"],
                "end": o.get("endTime"),
                "trace_id": o["traceId"],
                "level": o.get("level"),
                "output": out,
                "metadata": clean_md(o.get("metadata")),
            }
            if h_cmds[kind]:
                call.update(h_cmds[kind].pop(0))
            run["h_calls"].append(call)
    return run


# --------------------------------------------------------------------------- analysis
def key(vs) -> tuple:
    return tuple(sorted(vs))


def same_context(a: dict, b: dict) -> bool:
    return (
        a["target"] == b["target"]
        and a["database"] == b["database"]
        and a["metric"] == b["metric"]
        and a.get("baseline") == b.get("baseline")
    )


def analyse(runs: list[dict]) -> None:
    for r in runs:
        ok = [e for e in r["experiments"] if not e["error"] and e.get("score") is not None]
        base = next((e for e in ok if not e["vars"]), None)
        b = (base or (ok[0] if ok else {})).get("baseline") or {}
        r["baseline"] = {m: (base or {}).get(m, b.get(m)) for m in ("wape", "wql", "mase")}
        r["baseline_folds"] = base["per_fold"] if base else None
        r["freeze"] = r["freezes"][-1] if r["freezes"] else None
        r["n_exp"] = len(r["experiments"])
        r["tested"] = list(dict.fromkeys(v for e in r["experiments"] for v in e["vars"]))
        for e in r["experiments"]:
            e["after_freeze"] = bool(r["freeze"]) and e["time"] > r["freeze"]["time"]
            e["with_freeze"] = False
        if r["freeze"]:
            # experiments chained before `bp freeze` in the same shell command: Vibe froze before reading them
            ftool = next(
                (
                    t
                    for t in r["tools"]
                    if t["time"] >= r["freeze"]["time"] and any(s == "freeze" for s, _ in t["segments"])
                ),
                None,
            )
            if ftool:
                subs = [s for s, _ in ftool["segments"]]
                before = [e for e in r["experiments"] if e["time"] <= r["freeze"]["time"]]
                # walk back from the freeze: one trace per `experiment`, and per `ablate` the run of experiments
                # it launched (note "ablation: ..."; the subsets it reused have no trace in this command)
                for sub in reversed(subs[: subs.index("freeze")]):
                    if sub == "experiment" and before:
                        before.pop()["with_freeze"] = True
                    elif sub == "ablate":
                        while before and str(before[-1].get("note", "")).startswith(ABLATION_NOTE):
                            before.pop()["with_freeze"] = True
    for r in runs:
        # experiments of comparable runs (same target, database, metric and history-only baseline) can stand in
        # for an ablation Vibe did not re-run in this session: it saw them in `./bp history`.
        pool = [
            (e, r is o)
            for o in runs
            if same_context(o, r) and o["start"] <= r["start"]
            for e in o["experiments"]
            if not e["error"]
            and e.get("score") is not None
            and (o is not r or not r["freeze"] or e["time"] <= r["freeze"]["time"])
        ]
        r["checks"] = []
        f = r["freeze"]
        if not f or r["min_gain"] is None:
            continue
        kept = f["vars"]
        fin = min((e for e, _ in pool if key(e["vars"]) == key(kept)), key=lambda e: e["score"], default=None)
        r["final"] = fin
        if not kept:
            best = min((e for e, own in pool if own and e["vars"]), key=lambda e: e["score"], default=None)
            if best and r["baseline"].get(r["metric"]) is not None:
                gain = round(r["baseline"][r["metric"]] - best["score"], 4)
                folds_ok = r["baseline_folds"] and all(
                    x is not None and y is not None and x < y for x, y in zip(best["per_fold"], r["baseline_folds"])
                )
                r["checks"].append(
                    {
                        "kind": "empty",
                        "best": best,
                        "gain": gain,
                        "folds_ok": bool(folds_ok),
                        "meets": gain >= r["min_gain"] - 1e-9 and bool(folds_ok),
                    }
                )
            continue
        if fin is None:
            continue
        for v in kept:
            without = [(e, own) for e, own in pool if v not in e["vars"]]
            drop = [(e, own) for e, own in without if key(e["vars"]) == key([x for x in kept if x != v])]
            ref_drop = min(drop, key=lambda t: (not t[1], t[0]["score"]), default=None)
            ref_best = min(without, key=lambda t: t[0]["score"], default=None)
            c = {"kind": "kept", "var": v}
            for label, ref in (("drop", ref_drop), ("best_without", ref_best)):
                if ref:
                    e, own = ref
                    gain = round(e["score"] - fin["score"], 4)
                    folds_ok = all(
                        x is not None and y is not None and x < y for x, y in zip(fin["per_fold"], e["per_fold"])
                    )
                    c[label] = {
                        "exp": e,
                        "own": own,
                        "gain": gain,
                        "folds_ok": folds_ok,
                        "meets": gain >= r["min_gain"] - 1e-9 and folds_ok,
                    }
            r["checks"].append(c)


# --------------------------------------------------------------------------- rendering
def f4(x, n=4) -> str:
    return "n/a" if x is None else f"{x:.{n}f}"


def sgn(x, n=4) -> str:
    return "n/a" if x is None else f"{x:+.{n}f}"


def mfmt(metric: str, x) -> str:
    return f4(x, 3 if metric == "mase" else 4)


def vlist(vs, empty="(history only)") -> str:
    return ", ".join(f"`{v}`" for v in vs) if vs else empty


def esc(s: str, n: int | None = None) -> str:
    s = " ".join(str(s or "").split())
    if n and len(s) > n:
        s = s[: n - 1] + "…"
    return s.replace("|", "\\|")


def hm(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def run_title(r: dict) -> str:
    return f"{r['start']:%Y-%m-%d} {hm(r['start'])}–{hm(r['end'])} UTC"


def margin_flags(r: dict) -> list[str]:
    out = []
    for c in r.get("checks", []):
        if c["kind"] == "empty":
            if c["meets"]:
                out.append(
                    f"froze the empty set although `{'+'.join(c['best']['vars'])}` beat the baseline by "
                    f"{f4(c['gain'])} ≥ {r['min_gain']} on every fold"
                )
            continue
        for label in ("drop", "best_without"):
            ref = c.get(label)
            if ref and not ref["meets"]:
                why = (
                    f"gain {f4(ref['gain'])} < margin {r['min_gain']}"
                    if ref["gain"] < r["min_gain"]
                    else "gain does not hold on every fold"
                )
                out.append(
                    f"`{c['var']}`: {why} ({'drop-one ablation' if label == 'drop' else 'vs best set without it'})"
                )
                break
        else:
            if not c.get("drop") and not c.get("best_without"):
                out.append(f"`{c['var']}`: no experiment without it to compare with")
    return out


def render_run(r: dict, lf: Langfuse, idx: int, latest: bool) -> list[str]:
    m, L = r["metric"], []
    tag = "latest run" if latest else f"earlier run {idx}"
    L.append(f"### {r['target']}: {tag}, {run_title(r)}")
    L.append("")
    f = r["freeze"]
    L.append(
        f"- **Langfuse**: [tuner trace]({lf.trace_url(r['project'], r['trace_id'])}) · "
        f"[session `{r['session_id']}`]({lf.session_url(r['project'], r['session_id'])})"
        + (f" · [freeze trace]({lf.trace_url(r['project'], f['trace_id'])})" if f else "")
    )
    L.append(
        f"- **Setup**: tuning metric `{m}`, margin (min gain) {r['min_gain']}, database `{r['database']}`; "
        f"Vibe outcome `{r['exit_reason']}` (exit {r['exit_code']}, {r['steps']} steps"
        + (f", ${r['cost_usd']:.3f}" if isinstance(r.get("cost_usd"), (int, float)) else "")
        + f"); tool-access audit: {r['audit'] or 'n/a'}"
    )
    b = r["baseline"]
    L.append(
        f"- **History-only baseline** (validation folds): WAPE {f4(b.get('wape'))}, WQL {f4(b.get('wql'))}, "
        f"MASE {f4(b.get('mase'), 3)}"
    )
    L.append(
        f"- **Activity**: {r['n_exp']} experiments, {len(r['searches'])} `vars`/`search-vars` calls "
        f"showing {len(r['shown'])} distinct candidates, {len(r['h_calls'])} H-agent call(s)"
    )
    if f:
        fin = r.get("final")
        score = fin["score"] if fin else (f["output"] or {}).get(f"mean_{m}")
        L.append(
            f"- **Frozen**: {vlist(f['vars'])} at {f['time'][11:19]} UTC, {m} {mfmt(m, score)} vs baseline "
            f"{mfmt(m, b.get(m))} (Δ {sgn(None if score is None or b.get(m) is None else score - b[m])})"
        )
    else:
        L.append("- **Frozen**: no `bp freeze` in this run")
    L.append("")

    # candidate exploration
    L.append("**Candidates looked at** (`./bp vars` / `./bp search-vars` calls, in order):")
    L.append("")
    for s, a in r["searches"]:
        L.append(f"- `bp {s} {esc(a, 160)}`")
    if not r["searches"]:
        L.append("- none")
    if r["shown"]:
        tested_shown = [
            v for v in r["tested"] if v in r["shown"] or v.split("@")[0] in {x.split("@")[0] for x in r["shown"]}
        ]
        L.append("")
        unseen = [v for v in r["tested"] if v not in tested_shown]
        L.append(
            f"Of the {len(r['shown'])} candidates printed, {len(tested_shown)} were then tested"
            + (
                f"; tested without appearing in these listings (taken from `./bp history`, an H-agent result or a description): "
                f"{vlist(unseen)}."
                if unseen
                else "."
            )
        )
        L.append("")
        L.append(f"<details><summary>All {len(r['shown'])} candidates printed to Vibe</summary>")
        L.append("")
        L.append(", ".join(f"`{v}`" for v in r["shown"]))
        L.append("")
        L.append("</details>")
    L.append("")

    # experiments
    L.append(
        f"**Experiments** (one Langfuse trace each, in order; Δ = {m} minus the history-only baseline, "
        f"negative = better; folds = {m} per validation fold):"
    )
    L.append("")
    L.append("| # | UTC | variables | hypothesis (note) | WAPE | WQL | MASE | Δ " + m + " | folds | trace |")
    L.append("|---:|---|---|---|---:|---:|---:|---:|---|---|")
    for i, e in enumerate(r["experiments"], 1):
        link = f"[↗]({lf.trace_url(r['project'], e['trace_id'])})"
        flag = (
            " **(after freeze)**"
            if e.get("after_freeze")
            else " **(same shell command as the freeze)**"
            if e.get("with_freeze")
            else ""
        )
        if e["error"]:
            L.append(
                f"| {i} | {e['time'][11:19]} | {vlist(e['vars'])} | {esc(e['note'], 220)}{flag} | – | – | – | "
                f"error (no output) | | {link} |"
            )
            continue
        folds = "/".join(mfmt(m, x) for x in e["per_fold"])
        L.append(
            f"| {i} | {e['time'][11:19]} | {vlist(e['vars'])} | {esc(e['note'], 220)}{flag} | {f4(e['wape'])} | "
            f"{f4(e['wql'])} | {f4(e['mase'], 3)} | {sgn(e['delta'], 3 if m == 'mase' else 4)} | {folds} | {link} |"
        )
    L.append("")

    # H agent
    L.append("**H-agent calls** (`./bp discover` / `./bp fetch-series`):")
    L.append("")
    if not r["h_calls"]:
        L.append("- none")
    for h in r["h_calls"]:
        out = h["output"] or {}
        if isinstance(out, dict) and out.get("error"):
            res = "error: " + esc(out["error"].splitlines()[0], 200)
        elif h["kind"] == "discover":
            sigs = (out.get("answer") or {}).get("signals") or out.get("signals") or []
            res = f"{len(sigs)} dated signal(s): " + ", ".join(
                f"`{s.get('name')}` ({s.get('scope', 'all')}, announced {s.get('announced_on')})" for s in sigs
            )
        else:
            res = f"series `{out.get('name')}` ({out.get('periods')}, {esc(out.get('dataset'), 80)})"
        dur = ""
        if h.get("end"):
            dur = f", {int((ts(h, 'end') - ts(h, 'time')).total_seconds())} s"
        L.append(
            f'- **{h["kind"]}** at {h["time"][11:19]} UTC{dur}, query: "{esc(h.get("query") or "?", 300)}" '
            f"→ {res} ([trace]({lf.trace_url(r['project'], h['trace_id'])}))"
        )
    L.append("")

    # ablations (`./bp ablate`: the verdicts Vibe read)
    if r["ablations"]:
        L.append("**Ablations** (`./bp ablate`, drop-one verdicts as printed to Vibe):")
        L.append("")
        for a in r["ablations"]:
            L.append(
                f"- {a['time'][11:19]} UTC: {vlist(a['vars'])} at {mfmt(a.get('metric') or m, a['score'])}; "
                f"keep {vlist(a['keep'], '∅')}, drop {vlist(a['drop'], '∅')}"
            )
        L.append("")

    # kept vs dropped
    if f:
        override = ((f.get("output") or {}).get("margin") or {}).get("override")
        if override:
            L.append(f"**Margin rule overridden at the freeze**: {esc(override, 300)}")
            L.append("")
        L.append("**Kept vs dropped** (from the experiment traces):")
        L.append("")
        L.append("| variable | status | experiments | Δ alone | best Δ in a set containing it |")
        L.append("|---|---|---:|---:|---:|")
        ok = [e for e in r["experiments"] if not e["error"] and e.get("delta") is not None]
        nd = 3 if m == "mase" else 4
        for v in sorted(r["tested"], key=lambda v: (v not in f["vars"], v)):
            with_v = [e for e in ok if v in e["vars"]]
            alone = [e["delta"] for e in ok if e["vars"] == [v]]
            L.append(
                f"| `{v}` | {'**kept**' if v in f['vars'] else 'dropped'} | {len(with_v)} | "
                f"{sgn(min(alone), nd) if alone else ''} | {sgn(min((e['delta'] for e in with_v), default=None), nd)} |"
            )
        L.append("")
        L.append("**Vibe's rationale** (`bp freeze --why`, verbatim from the freeze trace):")
        L.append("")
        L.append("> " + esc(f["why"]))
        L.append("")
        # margin rule
        L.append(
            f"**Margin rule check** (keep a variable only if it lowers `{m}` by ≥ {r['min_gain']} vs the best "
            f"set without it, on every fold):"
        )
        L.append("")
        for c in r.get("checks", []):
            if c["kind"] == "empty":
                e = c["best"]
                L.append(
                    f"- Empty set frozen. Best experiment of the run: {vlist(e['vars'])} at {mfmt(m, e['score'])}, "
                    f"gain {f4(c['gain'])} vs baseline, every fold better: {'yes' if c['folds_ok'] else 'no'} → "
                    + ("**met the margin, yet not kept**" if c["meets"] else "below the rule, empty set consistent")
                )
                continue
            parts = []
            for label, title in (("drop", "drop-one"), ("best_without", "best set without it")):
                ref = c.get(label)
                if not ref:
                    parts.append(f"{title}: not run")
                    continue
                src = ("" if ref["own"] else " (from an earlier comparable run)") + (
                    " (run in the same shell command as the freeze, so not read before freezing)"
                    if ref["exp"].get("with_freeze")
                    else ""
                )
                parts.append(
                    f"{title} {vlist(ref['exp']['vars'])} = {mfmt(m, ref['exp']['score'])}{src} → gain "
                    f"{f4(ref['gain'])}, all folds {'yes' if ref['folds_ok'] else 'no'}"
                    f" → {'OK' if ref['meets'] else '**below the rule**'}"
                )
            L.append(f"- `{c['var']}`: " + "; ".join(parts))
        if not r.get("checks"):
            L.append("- no comparable experiment found")
        L.append("")
    final = r["messages"][-1] if r["messages"] else ""
    if final:
        note = " (the run stopped at the turn limit after freezing)" if r["exit_reason"] == "turn_limit" else ""
        L.append(f"<details><summary>Vibe's last message{note}</summary>")
        L.append("")
        L.append("> " + esc(final))
        L.append("")
        L.append("</details>")
        L.append("")
    L.append("<details><summary>Decision trail (reasoning spans and tool calls, in trace order)</summary>")
    L.append("")
    for kind, t, text in r["trail"]:
        L.append(f"- {t[11:19]} {'*reasoning*' if kind == 'reasoning' else '`tool`'}: {esc(text, 400)}")
    L.append("")
    L.append("</details>")
    L.append("")
    return L


def exec_summary(runs_by_t: dict, all_runs: list[dict], standalone_h: list[dict], day: str) -> list[str]:
    L = []
    n_exp = sum(r["n_exp"] for r in all_runs)
    n_h = sum(len(r["h_calls"]) for r in all_runs)
    L.append(
        f"- **Scope**: {len(all_runs)} `bp tune` runs found in Langfuse for {day} ("
        + ", ".join(f"{t} {len(runs_by_t.get(t, []))}" for t in TARGETS)
        + f"): {n_exp} experiments and "
        f"{n_h} H-agent calls launched by Vibe, all rebuilt from traces only."
    )
    for t in TARGETS:
        rs = runs_by_t.get(t) or []
        if not rs:
            L.append(f"- **{t}**: no tuning run in range.")
            continue
        r = rs[0]
        f, m = r["freeze"], r["metric"]
        fin = r.get("final")
        if f:
            score = fin["score"] if fin else None
            kept = (
                f"kept {vlist(f['vars'], 'nothing (history only)')}: {m} {mfmt(m, score)} vs baseline "
                f"{mfmt(m, r['baseline'].get(m))}"
            )
        else:
            kept = "no freeze"
        L.append(
            f"- **{t}** (latest, {hm(r['start'])} UTC): {kept}; {r['n_exp']} experiments, {len(r['h_calls'])} "
            f"H call(s). Frozen sets over the day: "
            + " → ".join(
                f"{hm(x['start'])} {('{' + ', '.join(x['freeze']['vars']) + '}' if x['freeze']['vars'] else '∅') if x['freeze'] else 'no freeze'}"
                + (f" (database `{x['database']}`)" if x["database"] != r["database"] else "")
                for x in reversed(rs)
            )
            + "."
        )
    for t in TARGETS:
        rs = [r for r in runs_by_t.get(t) or [] if r["database"] == (runs_by_t[t][0]["database"])]
        if not rs:
            continue
        ever_kept = {v for r in rs if r["freeze"] for v in r["freeze"]["vars"]}
        cnt = Counter(v for r in rs for v in r["tested"] if v not in ever_kept)
        rej = [f"`{v}` ({n}/{len(rs)})" for v, n in cnt.most_common() if n >= 2][:8]
        if rej:
            L.append(
                f"- **{t}, never kept although tested in ≥2 runs** (runs where tested / runs): " + ", ".join(rej) + "."
            )
    flags = [(r, fl) for r in all_runs for fl in margin_flags(r)]
    latest_flags = [(r, fl) for t in TARGETS for r in (runs_by_t.get(t) or [])[:1] for fl in margin_flags(r)]
    if latest_flags:
        parts = []
        for t in TARGETS:
            r = (runs_by_t.get(t) or [None])[0]
            if r is None or not margin_flags(r):
                continue
            items = []
            for c in r["checks"]:
                ref = c.get("drop") or c.get("best_without")
                if c["kind"] == "kept" and ref and not ref["meets"]:
                    tags = (["not on every fold"] if not ref["folds_ok"] else []) + (
                        ["ablation chained with the freeze, not read before it"]
                        if ref["exp"].get("with_freeze")
                        else []
                    )
                    items.append(f"`{c['var']}` {f4(ref['gain'])}" + (f" ({'; '.join(tags)})" if tags else ""))
                elif c["kind"] == "empty" and c["meets"]:
                    items.append("empty set frozen although a set met the margin")
            parts.append(
                f"{t}: {len(items)} of {len(r['freeze']['vars'])} kept variable(s) below the {r['min_gain']} "
                f"margin in the drop-one ablation, " + ", ".join(items)
            )
        L.append(
            "- **Margin rule, latest runs** (gain of each kept variable = score without it minus score of the frozen "
            "set): " + "; ".join(parts) + "."
        )
    else:
        L.append("- **Margin rule, latest runs**: every kept variable clears the margin on every fold.")
    L.append(
        f"- **Margin rule, all runs**: {len(flags)} flag(s) over {len(all_runs)} runs (details per run below). "
        f"Standalone H-agent runs outside any tuning session: {len(standalone_h)}."
    )
    return L


def cross_check(runs: list[dict], csv_path: Path) -> list[str]:
    L = []
    if not csv_path.exists():
        return [f"`{csv_path}` not found, cross-check skipped."]
    by_trace = {r["trace_id"]: r for r in runs}
    rows = list(csv.DictReader(csv_path.open()))
    exps = {e.get("run_id"): e for r in runs for e in r["experiments"] if e.get("run_id")}
    # current rationale per target, as written to reports/variables.md from the database
    rationales, vm = {}, csv_path.parent / "variables.md"
    if vm.exists():
        for sec in re.split(r"^## ", vm.read_text(), flags=re.M)[1:]:
            t = sec.split("\n", 1)[0].strip()
            m = re.search(r"\*\*Rationale \(frozen\)\*\*\s*\n\s*\n> (.+)", sec)
            if t in TARGETS and m:
                rationales[t] = m.group(1)
    L.append("| target | config | tuner trace | check | CSV (database) | Langfuse | match |")
    L.append("|---|---|---|---|---|---|---|")
    n_bad = 0
    for row in rows:
        tid = row["tuner_trace"].rstrip("/").rsplit("/", 1)[-1]
        r = by_trace.get(tid)
        if r is None:
            L.append(f"| {row['target']} | {row['config']} | `{tid[:8]}` | trace found | yes | no | **no** |")
            n_bad += 1
            continue
        f = r["freeze"] or {"vars": [], "output": {}, "time": ""}
        fin = exps.get((f["output"] or {}).get("experiment_run_id")) or r.get("final") or {}
        csv_vars = [v for v in row["vars"].split(",") if v]
        checks = [
            (
                "frozen vars",
                ", ".join(sorted(csv_vars)) or "∅",
                ", ".join(sorted(f["vars"])) or "∅",
                key(csv_vars) == key(f["vars"]),
            ),
            ("metric", row["metric"], r["metric"], row["metric"] == r["metric"]),
            (
                "frozen at (UTC, ±1 min)",
                row["frozen_at"],
                f["time"][:19].replace("T", " "),
                bool(f["time"])
                and abs(
                    (
                        datetime.fromisoformat(row["frozen_at"]).replace(tzinfo=timezone.utc) - ts(f, "time")
                    ).total_seconds()
                )
                <= 60,
            ),
            ("experiments", row["experiments"], str(r["n_exp"]), int(row["experiments"]) == r["n_exp"]),
            ("H calls", row["h_calls"], str(len(r["h_calls"])), int(row["h_calls"]) == len(r["h_calls"])),
        ]
        for mname in ("wape", "wql", "mase"):
            lv = fin.get(mname)
            cv = float(row[mname]) if row.get(mname) else None
            checks.append(
                (
                    mname,
                    row[mname],
                    f4(lv, 3 if mname == "mase" else 4),
                    lv is not None and cv is not None and abs(lv - cv) < 6e-4 * (10 if mname == "mase" else 1),
                )
            )
        why = rationales.get(row["target"]) if row["config"] == "current" else None
        if why is not None:
            checks.append(
                (
                    "rationale (variables.md vs freeze trace)",
                    f"{len(why)} chars",
                    f"{len(f['why'])} chars",
                    " ".join(why.split()) == " ".join(f["why"].split()),
                )
            )
        for name, a, b, ok in checks:
            n_bad += not ok
            L.append(
                f"| {row['target']} | {row['config']} | `{tid[:8]}` | {name} | {a} | {b} | "
                f"{'yes' if ok else '**no**'} |"
            )
    in_csv = {row["tuner_trace"].rstrip("/").rsplit("/", 1)[-1] for row in rows}
    extra = [r for r in runs if r["trace_id"] not in in_csv]
    L.insert(
        0,
        f"{len(rows)} configurations in `{csv_path.relative_to(REPO_ROOT)}`, {n_bad} mismatch(es). "
        f"Langfuse has {len(extra)} further tuner run(s) today that the CSV does not list (it keeps only the "
        f"previous and current configuration per target): "
        + ", ".join(f"{r['target']} {hm(r['start'])}" for r in sorted(extra, key=lambda r: r["start"]))
        + ". "
        "Scores of the frozen set are read from the experiment trace the freeze points to "
        "(`experiment_run_id`); the frozen-at time is compared within one minute because the database "
        "stamps the row just after the freeze span starts and the CSV rounds to the minute; the rationale "
        "of the current configurations is compared word for word with `reports/variables.md`.",
    )
    L.insert(1, "")
    return L


def render(raw: dict, lf: Langfuse, csv_path: Path | None) -> str:
    runs = []
    for root in raw["roots"]:
        runs.append(parse_run(root, raw["sessions"].get(root.get("sessionId"), []), raw["base_url"]))
    runs = [r for r in runs if r["target"] in TARGETS]
    runs.sort(key=lambda r: r["start"])
    analyse(runs)
    runs_by_t = {
        t: sorted([r for r in runs if r["target"] == t], key=lambda r: r["start"], reverse=True) for t in TARGETS
    }
    tuner_sessions = {r["session_id"] for r in runs}
    standalone_h = [
        o
        for o in raw.get("h_roots", [])
        if o.get("sessionId") not in tuner_sessions and o.get("parentObservationId") is None
    ]
    t0, t1 = raw["range"]
    day = (
        t0[:10]
        if t0.endswith("T00:00:00Z")
        and t1 == f"{datetime.fromisoformat(t0[:10]) + timedelta(days=1):%Y-%m-%d}T00:00:00Z"
        else f"{t0} – {t1}"
    )
    L = ["# What the Vibe tuner chose, rebuilt from Langfuse", ""]
    L.append(
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC by `backend/scripts/langfuse_summary.py` "
        f"from the Langfuse public API only (`GET /api/public/v2/observations`), range {t0} – {t1}. No database "
        f"was read to build the sections below; `reports/frozen_configs.csv` is used only for the cross-check at "
        f"the end. All scores are on the three validation folds the tuner is allowed to see; nothing here "
        f"concerns the test window."
    )
    L.append("")
    L.append(
        "**How a run is reconstructed.** Each `bp tune` is one trace `vibe-tuner:<target>` (Mistral Vibe with "
        "Mistral Large 4): reasoning spans, one tool span per shell call (the `./bp ...` command and the JSON it "
        "printed), and Vibe's messages. Every `./bp experiment` it launched is its own trace "
        "`bp-experiment:<target>` in the same Langfuse session (input: variables and the hypothesis note; output: "
        "WAPE/WQL/MASE per fold and the delta vs the history-only baseline), `./bp freeze` is a trace "
        "`bp-freeze:<target>` carrying the frozen set and the rationale, and H-agent calls (`./bp discover`, "
        "`./bp fetch-series`) are traces `h-agent-*` in the same session."
    )
    L.append("")
    L.append("## Executive summary")
    L.append("")
    L += exec_summary(runs_by_t, runs, standalone_h, day)
    L.append("")
    for t in TARGETS:
        rs = runs_by_t[t]
        L.append(f"## {t}")
        L.append("")
        if not rs:
            L.append("No tuning run in range.")
            L.append("")
            continue
        L.append(
            "| run (UTC) | metric / margin | database | experiments | H calls | frozen set | score vs baseline | margin flags | trace |"
        )
        L.append("|---|---|---|---:|---:|---|---|---|---|")
        for r in rs:
            fin, m = r.get("final"), r["metric"]
            sc = f"{mfmt(m, fin['score'])} vs {mfmt(m, r['baseline'].get(m))}" if fin else "–"
            fl = margin_flags(r)
            L.append(
                f"| {run_title(r)} | {m} / {r['min_gain']} | `{r['database']}` | {r['n_exp']} | {len(r['h_calls'])} | "
                f"{vlist(r['freeze']['vars'], '∅') if r['freeze'] else 'no freeze'} | {sc} | {len(fl)} | "
                f"[↗]({lf.trace_url(r['project'], r['trace_id'])}) |"
            )
        L.append("")
        if any(r["database"] != rs[0]["database"] for r in rs):
            L.append(
                f"Runs on another database than `{rs[0]['database']}` used different data (test database) and "
                f"are kept for completeness only."
            )
            L.append("")
        bases = {r["start"]: r["baseline"].get(r["metric"]) for r in rs}
        if len({v for v in bases.values() if v is not None}) > 1:
            L.append(
                "The history-only baseline differs between runs (the data or the context window changed in "
                "between), so scores are comparable within a run, not across runs."
            )
            L.append("")
        for i, r in enumerate(rs):
            L += render_run(r, lf, len(rs) - i, i == 0)
    if standalone_h:
        L.append("## H-agent runs outside tuning sessions")
        L.append("")
        for o in sorted(standalone_h, key=lambda o: o["startTime"]):
            L.append(
                f"- {o['startTime'][:19].replace('T', ' ')} UTC `{o['name']}`, session `{o.get('sessionId')}` "
                f"([trace]({lf.trace_url(o['projectId'], o['traceId'])}))"
            )
        L.append("")
    if csv_path:
        L.append("## Cross-check with `reports/frozen_configs.csv` (database)")
        L.append("")
        L += cross_check(runs, csv_path)
        L.append("")
    L.append("## Limits: what the traces do not give directly")
    L.append("")
    L.append(
        "- **Earlier experiments seen through `./bp history`.** Vibe reads previous sessions' experiments as "
        "printed JSON in a tool span, not as structured data of its own run. The margin check uses an earlier "
        "experiment only when that run is comparable (same database, metric and history-only baseline) and "
        "labels it."
    )
    L.append(
        "- **Tool timing.** Tool spans are written when Vibe receives the result, so their time is the "
        "completion time; experiment and freeze traces carry real execution times. Whether an experiment was "
        "read before the freeze is inferred from the shell command that contains `bp freeze`."
    )
    L.append(
        "- **Candidates shown.** Rebuilt by parsing the printed output of `vars` / `search-vars` (raw JSON or "
        "`jq`-compacted rows); a listing Vibe filtered differently could be missed. Screening scores exist only "
        "in that printed output."
    )
    L.append("- **Cost.** Token usage is recorded once for the whole Vibe run (on its last message), not per step.")
    L.append(
        "- **Database state.** Langfuse shows what the H agent returned (e.g. signals `inserted`, series "
        "registered), not the rows actually stored; the backtest run counter and the `tuning_runs` table are "
        "database-only."
    )
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--date", help="UTC day YYYY-MM-DD (default: today)")
    p.add_argument("--from", dest="t0", help="ISO start (overrides --date)")
    p.add_argument("--to", dest="t1", help="ISO end (overrides --date)")
    p.add_argument("--trace-id", action="append", default=[], help="restrict to these tuner traces (repeatable)")
    p.add_argument("--out", default=str(REPO_ROOT / "reports" / "vibe_choices_langfuse.md"))
    p.add_argument(
        "--check-csv",
        default=str(REPO_ROOT / "reports" / "frozen_configs.csv"),
        help="frozen configs CSV to cross-check ('' to skip)",
    )
    p.add_argument("--dump", help="also save the raw observations as JSON")
    p.add_argument("--load", help="render from a JSON saved with --dump instead of calling the API")
    a = p.parse_args(argv)
    day = a.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    t0 = a.t0 or f"{day}T00:00:00Z"
    t1 = a.t1 or (datetime.fromisoformat(day) + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
    lf = Langfuse()
    raw = json.loads(Path(a.load).read_text()) if a.load else collect(lf, t0, t1, a.trace_id)
    if a.dump:
        Path(a.dump).write_text(json.dumps(raw))
    md = render(raw, lf, Path(a.check_csv) if a.check_csv else None)
    Path(a.out).write_text(md)
    print(f"{len(raw['roots'])} tuner run(s), {sum(len(v) for v in raw['sessions'].values())} observations -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
