"""
Memoisation of the database reads behind the model inputs (features.py, catalogue lookups).

An experiment asks the same questions many times (`available_variables` ~20 times for a 5-variable set, the
same target history for every variable set), and a tuning session asks them again at every experiment.
Inside `memo.active()` the decorated functions are computed once per arguments and the result is reused;
outside it they read the database every time (one-shot CLIs and tests see fresh data by default).

- `bp worker` keeps the cache on for its whole life and clears it after any command that writes inputs
  (`discover`, `fetch-series`).
- `evaluate()` turns it on for the duration of one experiment (all folds share the reads).

Keys include `config.DATABASE`, so tests switching databases never mix results. Results are deep-copied on
the way out: callers may mutate what they get.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import wraps
from typing import Any

import pandas as pd

from .. import config


@dataclass
class _Store:
    depth: int = 0
    generation: int = 0  # bumped by clear(): a read that started before a clear() is not stored after it
    values: dict[tuple, Any] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0
    lock: threading.RLock = field(default_factory=threading.RLock)


_STORE = _Store()


def _key(x: Any) -> Any:
    match x:
        case pd.DatetimeIndex():
            return ("idx", x[0] if len(x) else None, len(x), x.freqstr)
        case list() | tuple():
            return tuple(_key(v) for v in x)
        case dict():
            return tuple(sorted((k, _key(v)) for k, v in x.items()))
        case pd.Timestamp():
            return x.date()
        case _:
            return x


def memoized(fn: Callable) -> Callable:
    """Cache `fn(*args)` while a `memo.active()` block (or the worker) is open."""

    @wraps(fn)
    def wrapper(*args):
        if not _STORE.depth:
            return fn(*args)
        key = (fn.__module__, fn.__qualname__, config.DATABASE, _key(args))
        with _STORE.lock:
            if key in _STORE.values:
                _STORE.hits += 1
                return copy.deepcopy(_STORE.values[key])
            generation = _STORE.generation
        value = fn(*args)
        with _STORE.lock:
            _STORE.misses += 1
            if _STORE.generation == generation and _STORE.depth:  # else new data was written meanwhile
                _STORE.values[key] = value
        return copy.deepcopy(value)

    return wrapper


@contextmanager
def active() -> Iterator[None]:
    """Cache the decorated reads inside the block; the cache is dropped when the outermost block exits."""
    with _STORE.lock:
        _STORE.depth += 1
    try:
        yield
    finally:
        with _STORE.lock:
            _STORE.depth -= 1
            if not _STORE.depth:
                _STORE.generation += 1
                _STORE.values.clear()


def clear() -> None:
    """Drop every cached value (new data was written: a signal, a fetched series)."""
    with _STORE.lock:
        _STORE.generation += 1
        _STORE.values.clear()


def stats() -> dict[str, int | bool]:
    with _STORE.lock:
        return {"on": bool(_STORE.depth), "entries": len(_STORE.values), "hits": _STORE.hits, "misses": _STORE.misses}
