"""
The output contract of the tuner tools (`bp vars|search-vars|experiment|ablate|history|freeze|eval`).

stdout is JSON lines: one JSON object per line, each with an `event` field:
- `result`: the answer of the command (exactly one, the last line on success);
- `error`: why the command failed (exactly one, the last line on failure; exit code != 0);
- `progress`: optional intermediate lines (e.g. one per ablation step).
Anything else on stdout (logs of the web-agent tools) is not JSON and is ignored by `parse`.

`parse(stdout)` returns the result (or error) object; callers never guess "the last line starting with {".
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Any


class Event(StrEnum):
    RESULT = "result"
    ERROR = "error"
    PROGRESS = "progress"


def emit(obj: dict[str, Any], event: Event = Event.RESULT) -> None:
    """Print one JSON line `{"event": ..., **obj}` and flush (the worker streams it back as is)."""
    line = json.dumps({"event": event.value, **obj}, ensure_ascii=False, separators=(",", ":"), default=str)
    print(line, flush=True)


def error(message: str, kind: str = "", **extra: Any) -> None:
    emit({"error": message, **({"type": kind} if kind else {}), **extra}, Event.ERROR)


def lines(stdout: str) -> list[dict[str, Any]]:
    """Every JSON object line of `stdout`, in order (non-JSON lines skipped)."""
    out = []
    for raw in stdout.splitlines():
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def parse(stdout: str) -> dict[str, Any]:
    """The final `result` / `error` object of a tool's stdout. Lines without `event` (older tools, the web
    agents) count as results. Raises ValueError when there is none."""
    objs = lines(stdout)
    final = [o for o in objs if o.get("event", Event.RESULT) in (Event.RESULT, Event.ERROR)]
    if not final:
        raise ValueError(f"no JSON result in the output: {stdout[-300:]!r}")
    return final[-1]
