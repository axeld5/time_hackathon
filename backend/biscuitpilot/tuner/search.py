"""
`bp search`: automated combination search on the validation folds (forward selection, then backward pruning
under the margin rule), so one agent turn explores hundreds of variable sets.

    bp search --target price [--from-search "unit value"] [--material palm_oil] [--vars a,b,c] [--top 20]
              [--start a,b] [--budget 150] [--max-size N] [--max-time 600] [--note "hypothesis"]
    bp search --target price --prune --vars a,b,c,d      # backward pruning only: a compliant subset of a set

Pool: `--vars` (explicit names), `--from-search "<words>"` (the `bp search-vars --query` hits),
`--material M` (the material's screening top, names suffixed @M), else the screening top `--top` of the
target. The pool may mix all of these.

1. Forward selection from `--start` (default: history only). Each round scores the current set plus each
   pool candidate (all in one batched Timestral call per chunk, cli.evaluate_many) and adds the candidate with
   the best mean gain, if it improves the mean at all (`--strict`: only if the gain is >= the margin AND
   positive on every fold). Variables that only help together get in this way; step 2 judges them. It stops
   when no candidate qualifies, when the budget / time is spent, or at `--max-size` if given (no size limit
   by default).
2. Backward pruning: while a kept variable fails its drop-one test (cli.drop_one_issue, config.DROP_ONE_RULE)
   or the set does not beat history only by the margin on every fold, the weakest variable is dropped.
   The result passes `freeze`'s margin rule by construction (checked with cli.margin_check).

Every evaluated set is a `forecast_experiments` row (note `search <id>: <step>`), so `history`, `ablate` and
`freeze` see them; sets already run are reused and cost nothing. `--budget` counts NEW experiments (every
validation fold each). Validation folds only: everything goes through cli.evaluate_many -> folds.assert_tuning_allowed.

Output: `path` (each step), `best` (the lowest score seen, rule or not), `compliant` (the set to freeze, with
the command), `top` (best 5 sets). Inside `bp tune` it runs as an async job of the worker (`./bp job <id>`).
"""

from __future__ import annotations

import argparse
import sys
import time
import uuid
from dataclasses import dataclass, field
from enum import StrEnum

from .. import config, screening, tracing
from ..forecast import folds
from . import cli, output

DEFAULT_BUDGET = 150
MAX_BUDGET = 600
DEFAULT_TOP = 20
MAX_POOL = 80
DEFAULT_MAX_TIME_S = 600
CHUNK = 6  # variable sets per batched step (holds the worker's model lock: keep it short)


class ForwardRule(StrEnum):
    """When forward selection adds the best candidate of a round."""

    IMPROVE = "improve"  # any mean gain (pruning enforces the margin rule afterwards)
    MARGIN = "margin"  # gain >= the margin and positive on every fold (`--strict`)


def step_lock():
    """The worker's model / database lock for one batched step (a no-op outside the worker)."""
    from .worker import step

    return step()


@dataclass
class Search:
    target: str
    metric: str
    min_gain: float
    note: str = ""
    budget: int = DEFAULT_BUDGET
    max_time_s: float = DEFAULT_MAX_TIME_S
    rule: ForwardRule = ForwardRule.IMPROVE
    search_id: str = field(default_factory=lambda: f"srch-{uuid.uuid4().hex[:8]}")
    evaluated: int = 0
    reused: int = 0
    seen: dict[frozenset, dict] = field(default_factory=dict)
    path: list[dict] = field(default_factory=list)

    def __post_init__(self):
        self.index = cli.RunIndex(self.target)
        self.started = time.monotonic()
        self.agent = cli._agent()

    # ------------------------------------------------------------------ scoring
    @property
    def out_of_budget(self) -> bool:
        return self.evaluated >= self.budget or time.monotonic() - self.started > self.max_time_s

    def score(self, run: dict | None) -> float:
        return float("inf") if run is None else cli._score(run, self.metric)

    def runs(self, sets: list[list[str]], step: str) -> list[dict | None]:
        """The run of each set: reused when already evaluated, else evaluated in batched chunks while the
        budget lasts (None = not evaluated: out of budget / time)."""
        out: list[dict | None] = [self.index.get(vs) for vs in sets]
        self.reused += sum(r is not None for r in out)
        todo = [k for k, r in enumerate(out) if r is None]
        for start in range(0, len(todo), CHUNK):
            room = self.budget - self.evaluated
            if room <= 0 or time.monotonic() - self.started > self.max_time_s:
                break
            chunk = todo[start : start + min(CHUNK, room)]
            with step_lock():
                results = cli.evaluate_many(self.target, [sets[k] for k in chunk])
                for k, res in zip(chunk, results):
                    run_id = f"exp-{uuid.uuid4().hex[:10]}"
                    note = f"search {self.search_id}: {step}" + (f" ({self.note})" if self.note else "")
                    cli._write_rows(run_id, self.target, sets[k], res, note, self.agent, None)
                    out[k] = self.index.add(run_id, sets[k], res)
            self.evaluated += len(chunk)
        for vs, r in zip(sets, out):
            if r is not None:
                self.seen[frozenset(vs)] = r
        return out

    def gains(self, worse: dict, better: dict) -> tuple[float, dict[str, float]]:
        """(mean gain, per-fold gains) of `better` over `worse` (positive = `better` wins)."""
        per_fold = cli._fold_gains(worse, better, self.metric)
        return worse[f"mean_{self.metric}"] - better[f"mean_{self.metric}"], per_fold

    def passes(self, gain: float, per_fold: dict[str, float]) -> bool:
        return gain >= self.min_gain and all(g > 0 for g in per_fold.values())

    def log(self, **step) -> None:
        step = {k: (cli._r(v) if isinstance(v, float) else v) for k, v in step.items()}
        self.path.append(step)
        output.emit({"search_id": self.search_id, "evaluated": self.evaluated, **step}, output.Event.PROGRESS)

    # ------------------------------------------------------------------ the two phases
    def forward(self, start: list[str], pool: list[str], max_size: int | None = None) -> list[str]:
        current = list(start)
        (cur,) = self.runs([current], "start")
        if cur is None:
            raise ValueError("no budget left to evaluate the start set")
        rnd = 0
        while (max_size is None or len(current) < max_size) and not self.out_of_budget:
            rnd += 1
            cands = [c for c in pool if c not in current]
            if not cands:
                break
            runs = self.runs([current + [c] for c in cands], f"forward {rnd}")
            scored = []
            for c, r in zip(cands, runs):
                if r is not None:
                    gain, per_fold = self.gains(cur, r)
                    scored.append((gain, c, per_fold, r))
            scored.sort(key=lambda x: -x[0])
            match self.rule:
                case ForwardRule.MARGIN:
                    ok = [x for x in scored if self.passes(x[0], x[2])]
                case ForwardRule.IMPROVE:
                    ok = [x for x in scored if x[0] > 0]
            top3 = [{"var": c, "gain": cli._r(g)} for g, c, _, _ in scored[:3]]
            if not ok:
                self.log(
                    phase="forward",
                    round=rnd,
                    action=f"stop: no candidate {'passes the margin' if self.rule is ForwardRule.MARGIN else 'improves'}",
                    tried=len(scored),
                    top=top3,
                )
                break
            gain, c, per_fold, r = ok[0]
            current, cur = current + [c], r
            self.log(
                phase="forward",
                round=rnd,
                action=f"add {c}",
                vars=current,
                score=r[f"mean_{self.metric}"],
                gain=gain,
                per_fold_gain={f: cli._r(g) for f, g in per_fold.items()},
                tried=len(scored),
                top=top3,
            )
        return current

    def prune(self, variables: list[str]) -> list[str] | None:
        """Drop the weakest variable until the set passes the margin rule; None = out of budget first."""
        current = list(variables)
        base = self.runs([[]], "baseline")[0]
        while current:
            (full,) = self.runs([current], "prune: set")
            if full is None:
                return None
            weakest: tuple[float, str, str] | None = None
            if len(current) >= 2:
                rest = [[x for x in current if x != v] for v in current]
                without = self.runs(rest, "prune: drop-one")
                if any(w is None for w in without):
                    return None
                for v, w in zip(current, without):
                    gain, per_fold = self.gains(w, full)
                    issue = cli.drop_one_issue(v, gain, per_fold, self.metric, self.min_gain)
                    if issue is not None and (weakest is None or gain < weakest[0]):
                        weakest = (gain, v, issue.kind.value)
            if weakest is None and base is not None:
                gain, per_fold = self.gains(base, full)
                if any(g < self.min_gain for g in per_fold.values()):  # the set vs history only, fold by fold
                    if len(current) == 1:
                        weakest = (gain, current[0], "does not beat history only by the margin on every fold")
                    else:  # drop the variable whose removal costs least
                        costs = [(self.gains(w, full)[0], v) for v, w in zip(current, without)]
                        g, v = min(costs)
                        weakest = (g, v, "the set does not beat history only by the margin on every fold")
            if weakest is None:
                return current
            gain, v, why = weakest
            current = [x for x in current if x != v]
            self.log(phase="prune", action=f"drop {v}", why=why, gain=gain, vars=current)
        return current

    # ------------------------------------------------------------------ summary
    def describe(self, run: dict | None, base: dict | None) -> dict | None:
        if run is None:
            return None
        out = {"vars": run["vars"], "score": run[f"mean_{self.metric}"], "run_id": run["run_id"]}
        if base is not None:
            gain, per_fold = self.gains(base, run)
            out["delta_vs_baseline"] = cli._r(0.0 - gain) or 0.0
            out["per_fold_delta"] = {f: cli._r(0.0 - g) or 0.0 for f, g in per_fold.items()}
        return out


def resolve_pool(
    target: str, vars_: list[str], query: str | None, material: str | None, top: int
) -> tuple[list[str], list[str]]:
    """(pool, skipped unknown names)."""
    pool = list(vars_)
    if query is not None or material or not vars_:  # `--from-search ""` = the screening top
        res = screening.search(target, material, query, max(1, min(top, MAX_POOL)))
        pool += [c["name"] for c in res["candidates"]]
    pool = list(dict.fromkeys(pool))[:MAX_POOL]
    unknown = set(cli.unknown_variables(target, pool))
    return [v for v in pool if v not in unknown], sorted(unknown)


def run(
    target: str,
    pool: list[str],
    start: list[str] | None = None,
    budget: int = DEFAULT_BUDGET,
    max_size: int | None = None,
    max_time_s: float = DEFAULT_MAX_TIME_S,
    metric: str | None = None,
    note: str = "",
    prune_only: bool = False,
    rule: ForwardRule = ForwardRule.IMPROVE,
) -> dict:
    metric = cli.resolve_metric(target, metric)
    min_gain = cli.resolve_min_gain(metric)
    s = Search(target, metric, min_gain, note, max(1, min(int(budget), MAX_BUDGET)), max_time_s, rule)
    start = list(dict.fromkeys(start or []))
    lf = tracing.langfuse()
    sid = tracing.env("BP_SESSION_ID") or s.search_id
    with tracing.session(sid, f"bp-search:{target}", tags=["search", target, s.agent]):
        with lf.start_as_current_observation(
            as_type="span",
            name=f"search:{target}",
            input={"pool": pool, "start": start, "budget": s.budget, "metric": metric, "prune_only": prune_only},
        ) as span:
            (base,) = s.runs([[]], "baseline")
            if prune_only:
                chosen = list(dict.fromkeys(start + pool))
            else:
                chosen = s.forward(start, [v for v in pool if v not in start], max_size)
            compliant = s.prune(chosen)
            index = s.index
            if compliant is None or cli.margin_check(target, compliant, metric, min_gain, index):
                # out of budget while pruning: the best compliant subset evaluated so far, else history only
                sub = cli.compliant_subset(target, chosen, metric, min_gain, index)
                compliant = sub["vars"] if sub else []
            span.update(output={"search_id": s.search_id, "evaluated": s.evaluated, "compliant": compliant})
    lf.flush()
    ranked = sorted(s.seen.values(), key=s.score)
    best = ranked[0] if ranked else None
    comp_run = index.get(compliant) if compliant else base
    names = ",".join(compliant)
    return {
        "search_id": s.search_id,
        "target": target,
        "metric": metric,
        "min_gain": min_gain,
        "pool": len(pool),
        "start": start,
        "evaluated": s.evaluated,
        "reused": s.reused,
        "budget": s.budget,
        "elapsed_s": round(time.monotonic() - s.started, 1),
        "stopped": "budget" if s.evaluated >= s.budget else "time" if s.out_of_budget else "converged",
        "baseline_history_only": base and base[f"mean_{metric}"],
        "path": s.path,
        "best": s.describe(best, base),
        "compliant": {
            **(s.describe(comp_run, base) or {"vars": compliant}),
            "passes_margin_rule": True,
            "freeze": f'./bp freeze --target {target} --vars "{names}" --why "kept: ...; dropped: ..."',
        },
        "top": [s.describe(r, base) for r in ranked[:5]],
        "note": "every set above is an experiment row (bp history); `compliant` passes freeze's margin rule. "
        "best != compliant when the best set keeps variables under the margin.",
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "search":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp search", description="Forward selection + pruning on the validation folds")
    p.add_argument("--target", required=True, choices=list(config.TARGETS))
    p.add_argument("--vars", default="", help="explicit pool (comma-separated; with --prune: the set to prune)")
    p.add_argument("--from-search", default=None, help="add the `search-vars --query` hits to the pool")
    p.add_argument("--material", default=None, help="add the material's screening top (names @material)")
    p.add_argument("--top", type=int, default=DEFAULT_TOP, help=f"candidates taken from search-vars (max {MAX_POOL})")
    p.add_argument("--start", default="", help="initial set (default: history only)")
    p.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help=f"new experiments at most (max {MAX_BUDGET})")
    p.add_argument("--max-size", type=int, default=None, help="largest set (default: no limit)")
    p.add_argument("--max-time", type=float, default=DEFAULT_MAX_TIME_S, help="seconds")
    p.add_argument("--prune", action="store_true", help="backward pruning of --vars only")
    p.add_argument("--strict", action="store_true", help="forward steps must pass the margin rule themselves")
    p.add_argument("--metric", choices=list(config.TUNING_METRICS), default=None)
    p.add_argument("--note", default="", help="the hypothesis behind the pool")
    a = p.parse_args(argv)
    try:
        vars_ = cli._parse_vars(a.vars)
        if a.prune:
            if not vars_:
                raise ValueError("--prune needs --vars <the set to prune>")
            pool, unknown = vars_, sorted(set(cli.unknown_variables(a.target, vars_)))
            if unknown:
                raise ValueError(f"unknown variables for {a.target}: {unknown}")
        else:
            pool, unknown = resolve_pool(a.target, vars_, a.from_search, a.material, a.top)
        if not pool and not a.prune:
            raise ValueError("empty pool: give --vars, --from-search or --material (or run screen-vars first)")
        res = run(
            a.target,
            pool,
            cli._parse_vars(a.start),
            a.budget,
            a.max_size,
            a.max_time,
            a.metric,
            a.note,
            a.prune,
            ForwardRule.MARGIN if a.strict else ForwardRule.IMPROVE,
        )
        if unknown:
            res["skipped_unknown"] = unknown
        output.emit(res)
    except (ValueError, folds.HoldoutAccessError) as e:
        output.error(str(e), type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
