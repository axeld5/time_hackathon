"""
Derived candidate variables: `bp derive` lets the tuning agent build new covariates from existing series.

    bp derive --target price --name cocoa_yoy --expr "yoy(fred_pcocousdm)" --why "cocoa price momentum"
    bp derive --target price --name palm_spread --expr "ratio(uv_151110_all, fred_ppoilusdm)"
    bp derive --target volume --name origin_food --expr "lag(per_flow(prod_{country}_c10), 3)"
    bp derive --list

Grammar (parsed here, never evaluated as code):
    expr := input | fn "(" args ")"
    lag(x, k)            x shifted k periods later (1 <= k <= 24): the value at t is x at t - k
    diff(x)              x[t] - x[t-1]
    yoy(x)               x[t] / x[t-12] - 1 (one season)
    ratio(a, b)          a / b (b = 0 -> missing)
    mul(a, b)            a * b
    sub(a, b)            a - b (a spread, e.g. of two z-scores)
    mean(x1, ..., xn)    the average of 2..8 distinct expressions where they have values (a composite index:
                         several redundant signals in ONE variable, usually mean(zscore(a), zscore(b), ...)).
                         No repeated term: equal weights only, so a composite hides no tuned weights.
    rolling_mean(x, k)   trailing mean of the last k periods (2 <= k <= 24)
    zscore(x)            (x - expanding mean) / expanding std, from data up to t only (>= 12 points)
    per_flow(template)   import targets only: each flow gets the catalogue series named by the template with
                         its own {country} (origin ISO2), {hs6} or {nace} (its material's NACE code, then the
                         parent codes): per_flow(prod_{country}_{nace}), per_flow(uv_{hs6}_all)
An input is a catalogue name (`bp search-vars`, without `@scope`), a base 'past' variable of `bp vars`
(cocoa_price, matched_sector_origin, hs6_total_imports, ...) or another dv_* variable. The result is named
dv_<name> and is a 'past' covariate like a catalogue series: `@<material_id>` scopes it, it is screened by
`bp screen-vars`, listed by `bp vars` / `bp search-vars` and usable by experiment / ablate / search / freeze.

Point in time. Values are computed at each decision d from the inputs as published at d: every input series
is read with its own SQL cutoff (period < d - its publication lag, features._index_values /
_per_series_matrix), and every operation only looks backwards (shift, trailing windows, expanding moments).
So the value at period t never depends on data after t nor on anything unpublished at d (tested by
tests/test_explore.py). The derived variable's publication lag is the largest of its inputs'.

Only the definition is stored (table derived_variables, migration 0008).
"""

from __future__ import annotations

import argparse
import re
import sys
import warnings
from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import StrEnum

import numpy as np
import pandas as pd

from .. import catalogue, config, db, refdata, tracing
from ..tuner import output
from . import features, folds, memo
from .folds import as_date
from .memo import memoized

PREFIX = "dv_"
INDEX_PREFIX = "DERIVED"
MAX_LAG = 24
MAX_NODES = 30
MAX_DEPTH = 6
ZSCORE_MIN_POINTS = 12
PLACEHOLDERS = ("{country}", "{hs6}", "{nace}")


class Fn(StrEnum):
    LAG = "lag"
    DIFF = "diff"
    YOY = "yoy"
    RATIO = "ratio"
    MUL = "mul"
    SUB = "sub"
    MEAN = "mean"
    ROLLING_MEAN = "rolling_mean"
    ZSCORE = "zscore"
    PER_FLOW = "per_flow"


class Arg(StrEnum):
    EXPR = "expression"
    INT = "integer"
    TEMPLATE = "template"


SIGNATURE: dict[Fn, tuple[Arg, ...]] = {
    Fn.LAG: (Arg.EXPR, Arg.INT),
    Fn.DIFF: (Arg.EXPR,),
    Fn.YOY: (Arg.EXPR,),
    Fn.RATIO: (Arg.EXPR, Arg.EXPR),
    Fn.MUL: (Arg.EXPR, Arg.EXPR),
    Fn.SUB: (Arg.EXPR, Arg.EXPR),
    Fn.MEAN: (Arg.EXPR, Arg.EXPR),  # variadic: MEAN_ARGS expressions
    Fn.ROLLING_MEAN: (Arg.EXPR, Arg.INT),
    Fn.ZSCORE: (Arg.EXPR,),
    Fn.PER_FLOW: (Arg.TEMPLATE,),
}
INT_RANGE = {Fn.LAG: (1, MAX_LAG), Fn.ROLLING_MEAN: (2, MAX_LAG)}
MEAN_ARGS = (2, 8)


class Source(StrEnum):
    """Where an input's values come from."""

    CATALOGUE = "catalogue"  # a catalogue series (real_indices)
    BASE_INDEX = "base_index"  # a base variable reading one real_indices series
    BASE_PER_SERIES = "base_per_series"  # a per-flow base variable (matched_sector_origin, ...)
    DERIVED = "derived"  # another dv_* variable


class DeriveError(ValueError):
    """The expression or the name was refused."""


@dataclass(frozen=True)
class Input:
    name: str
    source: Source
    index_id: str = ""  # CATALOGUE / BASE_INDEX


@dataclass(frozen=True)
class Template:
    text: str


@dataclass(frozen=True)
class Call:
    fn: Fn
    args: tuple  # Node | int | Template


# --------------------------------------------------------------------------- parsing
_TOKEN = re.compile(r"\s*(?:(?P<num>\d+)|(?P<name>[a-z0-9_{}]+)|(?P<sym>[(),]))")


def _tokens(expr: str) -> list[str]:
    text, pos, out = expr.strip().lower(), 0, []
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise DeriveError(
                f"unexpected character {text[pos]!r} at {pos}: only names, integers, ( ) and , are allowed"
            )
        out.append(m.group("num") or m.group("name") or m.group("sym"))
        pos = m.end()
        while pos < len(text) and text[pos].isspace():
            pos += 1
    return out


def parse(expr: str) -> Call | Input | Template:
    """The syntax tree of `expr` (inputs not resolved yet: Input(name, source=None-like placeholder))."""
    toks = _tokens(expr)
    if not toks:
        raise DeriveError("empty expression")
    pos = 0
    nodes = 0

    def node(depth: int, want: Arg):
        nonlocal pos, nodes
        nodes += 1
        if depth > MAX_DEPTH or nodes > MAX_NODES:
            raise DeriveError(f"expression too large (at most {MAX_NODES} terms, nesting {MAX_DEPTH})")
        if pos >= len(toks):
            raise DeriveError("the expression ends too early")
        tok = toks[pos]
        pos += 1
        match want:
            case Arg.INT:
                if not tok.isdigit():
                    raise DeriveError(f"expected an integer, got {tok!r}")
                return int(tok)
            case Arg.TEMPLATE:
                if not any(p in tok for p in PLACEHOLDERS):
                    raise DeriveError(f"per_flow needs a template with {'/'.join(PLACEHOLDERS)}, got {tok!r}")
                return Template(tok)
        if tok in "(),":
            raise DeriveError(f"unexpected {tok!r}")
        if pos < len(toks) and toks[pos] == "(":
            try:
                fn = Fn(tok)
            except ValueError:
                raise DeriveError(f"unknown function {tok!r}; one of {[f.value for f in Fn]}") from None
            pos += 1
            args = []
            kinds = SIGNATURE[fn]
            if fn is Fn.MEAN:
                kinds = (Arg.EXPR,) * (1 + sum(1 for t in _top_level(toks, pos) if t == ","))
                if not MEAN_ARGS[0] <= len(kinds) <= MEAN_ARGS[1]:
                    raise DeriveError(f"mean() takes {MEAN_ARGS[0]} to {MEAN_ARGS[1]} expressions")
            for k, kind in enumerate(kinds):
                if k:
                    if pos >= len(toks) or toks[pos] != ",":
                        raise DeriveError(f"{fn}() takes {len(kinds)} argument(s)")
                    pos += 1
                args.append(node(depth + 1, kind))
            if pos >= len(toks) or toks[pos] != ")":
                raise DeriveError(f"{fn}() takes {len(kinds)} argument(s): missing ')'")
            pos += 1
            if fn is Fn.MEAN and len({to_text(a) for a in args}) < len(args):
                raise DeriveError(
                    "mean() takes each expression once: repeating one to weight it is a tuning knob the margin "
                    "rule cannot see"
                )
            if fn in INT_RANGE:
                lo, hi = INT_RANGE[fn]
                if not lo <= args[1] <= hi:
                    raise DeriveError(f"{fn}(x, k) needs {lo} <= k <= {hi}")
            return Call(fn, tuple(args))
        if "{" in tok or "}" in tok:
            raise DeriveError(f"a template ({tok}) is only allowed inside per_flow(...)")
        if Fn.__members__.get(tok.upper()) is not None:
            raise DeriveError(f"{tok} is a function: {tok}(...)")
        return Input(tok, Source.CATALOGUE)  # resolved by `resolve`

    tree = node(0, Arg.EXPR)
    if pos != len(toks):
        raise DeriveError(f"unexpected {' '.join(toks[pos:])!r} after the expression")
    return tree


def _top_level(toks: list[str], pos: int):
    """The tokens of one call's argument list (from just after its '('), nested calls skipped."""
    depth = 0
    for t in toks[pos:]:
        if t == "(":
            depth += 1
        elif t == ")":
            if depth == 0:
                return
            depth -= 1
        elif depth == 0:
            yield t


def to_text(n) -> str:
    match n:
        case Input(name=name):
            return name
        case Template(text=text):
            return text
        case int():
            return str(n)
        case Call(fn=fn, args=args):
            return f"{fn.value}({', '.join(to_text(a) for a in args)})"
    raise TypeError(n)


# --------------------------------------------------------------------------- inputs
@memoized
def definitions() -> dict[str, dict]:
    """name -> latest stored definition."""
    try:
        df = db.query_df(
            "SELECT name, expr, inputs, publication_lag, per_series, target, description, first_period, n_points, "
            "created_at FROM {db}.derived_variables FINAL ORDER BY name"
        )
    except Exception:  # noqa: BLE001 - table missing in a database not migrated yet
        return {}
    out = {}
    for r in df.to_dict("records"):
        r["inputs"] = [str(x) for x in r["inputs"]]
        r["first_period"] = pd.Timestamp(r["first_period"]).date()
        out[str(r["name"])] = r
    return out


def _resolve_input(name: str, target: str, seen: frozenset[str]) -> Input:
    if catalogue.SCOPE_SEP in name:
        raise DeriveError(f"{name}: scope the derived variable when you use it (dv_x@material), not its inputs")
    if name.startswith(PREFIX):
        if name in seen:
            raise DeriveError(f"{name} refers to itself")
        if name not in definitions():
            raise DeriveError(f"unknown derived variable {name}")
        return Input(name, Source.DERIVED)
    base = config.BASE_VARIABLES_BY_NAME.get(name)
    if base is not None:
        if base.kind != "past":
            raise DeriveError(f"{name} is a calendar ('known') variable: only 'past' series can be derived")
        if base.per_series:
            if config.TARGETS[target] != "supplier_id":
                raise DeriveError(f"{name} is a per-flow variable: only for the import targets")
            return Input(name, Source.BASE_PER_SERIES)
        return Input(name, Source.BASE_INDEX, base.index_id)
    entry = catalogue.lookup(name)
    if entry is None:
        raise DeriveError(f"unknown input {name}: a catalogue name (bp search-vars), a base 'past' variable or dv_*")
    return Input(name, Source.CATALOGUE, entry["index_id"])


def resolve(tree, target: str, seen: frozenset[str] = frozenset()):
    """The tree with every input resolved (and checked for `target`)."""
    match tree:
        case Input(name=name):
            return _resolve_input(name, target, seen)
        case Call(fn=Fn.PER_FLOW, args=(Template() as tpl,)):
            if config.TARGETS[target] != "supplier_id":
                raise DeriveError("per_flow(...) needs an import target (price, volume): one row per flow")
            if not _template_ids(tpl.text):
                raise DeriveError(f"per_flow({tpl.text}) names no catalogue series for any flow")
            return tree
        case Call(fn=fn, args=args):
            return Call(fn, tuple(a if isinstance(a, int) else resolve(a, target, seen) for a in args))
    raise TypeError(tree)


def _walk(tree):
    yield tree
    if isinstance(tree, Call):
        for a in tree.args:
            if isinstance(a, Call | Input | Template):
                yield from _walk(a)


def inputs_of(tree) -> list[str]:
    return list(
        dict.fromkeys(
            n.name if isinstance(n, Input) else n.text for n in _walk(tree) if isinstance(n, Input | Template)
        )
    )


def _flow_names(template: str, sup, mats: dict) -> list[str]:
    """Catalogue names of a per_flow template for one supplier, most specific first (NACE chain)."""
    m = mats.get(sup.material_id) if sup is not None else None
    if m is None or ("{hs6}" in template and not m.hs6):
        return []
    fields = {"country": sup.country.lower(), "hs6": m.hs6}
    if "{nace}" in template:
        return [template.format(nace=code.lower(), **fields) for code in refdata.nace_chain(m.nace)]
    return [template.format(**fields)]


@memoized
def _template_ids(template: str) -> dict[str, str]:
    """supplier_id -> real_indices id of its series named by the template (absent: no series)."""
    mats = refdata.materials_by_id()
    out = {}
    for sup in refdata.suppliers():
        for name in _flow_names(template, sup, mats):
            entry = catalogue.lookup(name)
            if entry is not None:
                out[sup.supplier_id] = entry["index_id"]
                break
    return out


def _lag(tree) -> int:
    lags = [0]
    for n in _walk(tree):
        match n:
            case Input(source=Source.CATALOGUE | Source.BASE_INDEX, index_id=index_id):
                lags.append(config.index_lag(index_id))
            case Input(source=Source.BASE_PER_SERIES, name=name):
                lags.append(_per_series_lag(config.BASE_VARIABLES_BY_NAME[name]))
            case Input(source=Source.DERIVED, name=name):
                lags.append(int(definitions()[name]["publication_lag"]))
            case Template(text=text):
                lags.extend(config.index_lag(i) for i in _template_ids(text).values())
    return max(lags)


def _per_series_lag(var: config.Variable) -> int:
    if var.source == "supply_flows":
        return config.PUBLICATION_LAG["comext"]
    return config.index_lag(var.index_id.replace("{", "").replace("}", ""))


def _is_per_series(tree) -> bool:
    for n in _walk(tree):
        match n:
            case Input(source=Source.BASE_PER_SERIES) | Template():
                return True
            case Input(source=Source.DERIVED, name=name) if definitions()[name]["per_series"]:
                return True
    return False


def _index_ids(tree, target: str) -> set[str]:
    """Every real_indices id the tree reads (to apply config.CATALOGUE_EXCLUDE)."""
    out = set()
    for n in _walk(tree):
        match n:
            case Input(source=Source.CATALOGUE | Source.BASE_INDEX, index_id=index_id):
                out.add(index_id)
            case Input(source=Source.DERIVED, name=name):
                out |= _index_ids(resolve(parse(definitions()[name]["expr"]), target, frozenset({name})), target)
            case Template(text=text):
                out |= set(_template_ids(text).values())
    return out


# --------------------------------------------------------------------------- values (point in time)
def _frame(x: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame(x.T)  # (L, B): time on the rows, so pandas windows run backwards in time


def _apply(fn: Fn, args: list) -> np.ndarray:
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        match fn:
            case Fn.LAG:
                out = _frame(args[0]).shift(args[1])
            case Fn.DIFF:
                out = _frame(args[0]).diff()
            case Fn.YOY:
                x = _frame(args[0])
                out = x / x.shift(config.SEASON_LENGTH) - 1
            case Fn.RATIO:
                out = _frame(args[0]) / _frame(args[1])
            case Fn.MUL:
                out = _frame(args[0]) * _frame(args[1])
            case Fn.SUB:
                out = _frame(args[0]) - _frame(args[1])
            case Fn.MEAN:
                out = pd.DataFrame(np.nanmean(np.stack(args), axis=0).T)
            case Fn.ROLLING_MEAN:
                out = _frame(args[0]).rolling(args[1], min_periods=args[1]).mean()
            case Fn.ZSCORE:
                x = _frame(args[0])
                exp = x.expanding(min_periods=ZSCORE_MIN_POINTS)
                out = (x - exp.mean()) / exp.std()
            case _:
                raise TypeError(fn)
    arr = np.array(out.to_numpy(dtype=float).T)  # a writable copy
    arr[~np.isfinite(arr)] = np.nan
    return arr


def _eval(tree, target: str, ids: list[str], index: pd.DatetimeIndex, d: date) -> np.ndarray:
    B = len(ids)
    match tree:
        case Input(source=Source.CATALOGUE | Source.BASE_INDEX, index_id=index_id):
            return np.tile(features._index_values(index_id, index, d), (B, 1))
        case Input(source=Source.BASE_PER_SERIES, name=name):
            return features._per_series_matrix(config.BASE_VARIABLES_BY_NAME[name], ids, index, d)[0]
        case Input(source=Source.DERIVED, name=name):
            return values(name, target, ids, index, d)
        case Call(fn=Fn.PER_FLOW, args=(Template(text=text),)):
            by_flow = _template_ids(text)
            out = np.full((B, len(index)), np.nan)
            for b, sid in enumerate(ids):
                if sid in by_flow:
                    out[b] = features._index_values(by_flow[sid], index, d)
            return out
        case Call(fn=fn, args=args):
            return _apply(fn, [a if isinstance(a, int) else _eval(a, target, ids, index, d) for a in args])
    raise TypeError(tree)


@memoized
def values(name: str, target: str, series_ids: list[str], index: pd.DatetimeIndex, decision) -> np.ndarray:
    """(B, len(index)) values of a derived variable for these series, as known at `decision` (NaN where
    nothing was published yet). The caller fills / standardises like any 'past' covariate."""
    defn = definitions().get(name)
    if defn is None:
        raise ValueError(f"unknown derived variable {name}")
    tree = resolve(parse(defn["expr"]), target, frozenset({name}))
    return _eval(tree, target, list(series_ids), index, as_date(decision))


# --------------------------------------------------------------------------- registry
def index_id(name: str, lag: int) -> str:
    """The pseudo real_indices id of a derived variable: config.index_lag reads its lag from it."""
    return f"{INDEX_PREFIX}/{name}/lag{int(lag)}"


@memoized
def usable(name: str, target: str) -> bool:
    """The derived variable can be given to `target` (import-only constructs, excluded inputs)."""
    defn = definitions().get(name)
    if defn is None:
        return False
    try:
        tree = resolve(parse(defn["expr"]), target, frozenset({name}))
    except DeriveError:
        return False
    return not any(catalogue.excluded(target, i) for i in _index_ids(tree, target))


def entry(name: str) -> dict | None:
    """Catalogue-like entry of a derived variable (features.catalogue_variable, screening, search-vars)."""
    defn = definitions().get(name)
    if defn is None:
        return None
    return {
        "name": name,
        "index_id": index_id(name, defn["publication_lag"]),
        "dataset": "derived",
        "first_period": defn["first_period"],
        "n_points": int(defn["n_points"]),
        "publication_lag": int(defn["publication_lag"]),
        "materials": [],
        "per_series": bool(defn["per_series"]),
        "description": f"Derived: {defn['expr']}" + (f" ({defn['description']})" if defn["description"] else ""),
    }


def entries(target: str | None = None) -> pd.DataFrame:
    """Every derived variable (usable for `target` if given) as catalogue rows."""
    rows = [entry(n) for n in definitions() if target is None or usable(n, target)]
    return pd.DataFrame([r for r in rows if r], columns=list(catalogue.COLUMNS) + ["per_series"])


# --------------------------------------------------------------------------- bp derive
def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9_]+", "_", name.strip().lower()).strip("_")
    s = s[len(PREFIX) :] if s.startswith(PREFIX) else s
    if not s:
        raise DeriveError("--name is empty")
    return PREFIX + s[:40]


def define(target: str, name: str, expr: str, why: str = "") -> dict:
    """Check, store and screen a derived variable; returns its summary for the agent."""
    if target not in config.TARGETS:
        raise DeriveError(f"unknown target {target}")
    name = slug(name)
    tree = resolve(parse(expr), target, frozenset({name}))
    text = to_text(tree)
    old = definitions().get(name)
    if old is not None and old["expr"] != text:
        raise DeriveError(f"{name} already exists as {old['expr']}: choose another --name")
    excluded = [i for i in _index_ids(tree, target) if catalogue.excluded(target, i)]
    if excluded:
        raise DeriveError(f"{target} may not use {excluded} (config.CATALOGUE_EXCLUDE)")
    lag, per_series = _lag(tree), _is_per_series(tree)
    # the values at the last validation fold: is there anything at all?
    last = max(folds.validation_folds())
    ids = features.series_ids_for(target)
    hist = features.history_index(config.add_periods(last, -config.target_lag(target)))
    x = _eval(tree, target, ids, hist, last)
    finite = np.isfinite(x).any(axis=0)
    if not finite.any():
        raise DeriveError(f"{text} has no value before the last validation fold {last}")
    first = hist[int(np.argmax(finite))].date()
    if old is None:
        db.insert_df(
            "derived_variables",
            pd.DataFrame(
                [
                    {
                        "name": name,
                        "expr": text,
                        "inputs": inputs_of(tree),
                        "publication_lag": lag,
                        "per_series": int(per_series),
                        "target": target,
                        "description": " ".join(why.split())[:300],
                        "first_period": first,
                        "n_points": int(finite.sum()),
                        "session_id": tracing.env("BP_SESSION_ID") or "",
                        "agent": tracing.env("BP_AGENT") or ("vibe" if tracing.env("BP_SESSION_ID") else "human"),
                        "created_at": datetime.now(timezone.utc).replace(tzinfo=None),
                    }
                ]
            ).astype({"publication_lag": "uint8", "per_series": "uint8", "n_points": "uint32"}),
        )
        memo.clear()  # the registry changed: cached lookups must see the new variable
    out = {
        "name": name,
        "expr": text,
        "created": old is None,
        "inputs": inputs_of(tree),
        "publication_lag": lag,
        "per_series": per_series,
        "first_period": str(first),
        "points_before_last_fold": int(finite.sum()),
        "screening": _screen(name, target),
        "use": f"./bp experiment --target {target} --vars {name}"
        + (" (or with @<material_id> for one material's flows)" if config.TARGETS[target] == "supplier_id" else ""),
    }
    return out


def _screen(name: str, target: str) -> dict | None:
    from .. import screening

    df = screening.screen(target, entries=entries(target).query("name == @name"))
    if df.empty:
        return {"note": "too few overlapping points before the first validation fold to score it"}
    best = df.sort_values("score", ascending=False)
    top = best[best["scope"] == "all"].head(1)
    return {
        "all": None if top.empty else {"score": float(top["score"].iloc[0]), "lag": int(top["best_lag"].iloc[0])},
        "best_materials": [
            {"material": r.scope, "score": r.score, "lag": int(r.best_lag)}
            for r in best[best["scope"] != "all"].head(3).itertuples()
        ],
    }


def listing(target: str | None) -> dict:
    return {
        "derived": [
            {k: (str(v) if isinstance(v, date) else v) for k, v in e.items() if k not in ("materials", "dataset")}
            for e in entries(target).to_dict("records")
        ]
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "derive":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp derive", description="Define a derived candidate variable")
    p.add_argument("--target", choices=list(config.TARGETS), default=None)
    p.add_argument("--name", default="", help="short name (stored as dv_<name>)")
    p.add_argument("--expr", default="", help="e.g. yoy(fred_pcocousdm), ratio(a, b), lag(x, 3)")
    p.add_argument("--why", default="", help="the hypothesis (stored with the definition)")
    p.add_argument("--list", action="store_true", help="list the derived variables")
    a = p.parse_args(argv)
    try:
        if a.list:
            output.emit(listing(a.target))
        else:
            if not (a.target and a.name and a.expr):
                raise DeriveError("--target, --name and --expr are required (or --list)")
            output.emit(define(a.target, a.name, a.expr, a.why))
    except (DeriveError, folds.HoldoutAccessError) as e:
        output.error(str(e), "DeriveError")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
