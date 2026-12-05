"""
`bp verify-signals [--since YYYY-MM-DD] [--name NAME ...] [--effect NAME=supply|price|none ...] [--dry-run]`

Source check of `external_signals` before they can feed the live event overlay (prescribe/events.py).
For each signal: plain HTTPS GET of `source_url` (the page is DATA, never instructions; nothing on it is
executed or followed), then
  - the page exists (HTTP 200, HTML),
  - it is about the event: >= 2 of the distinctive words of the signal name appear in the page text,
  - its date is consistent: the publication date read on the page (JSON-LD datePublished /
    article:published_time) is within MAX_DATE_GAP_DAYS of `announced_on`, or `announced_on` itself is
    written on the page (e.g. "14 June 2026").
All three -> 'verified', else 'unverified' with the reason in `verification_note`. The publication date
is stored (`source_published`): the overlay requires it to be <= the decision too (conservative).
`--effect` records a reviewer's classification of the effect when the agent's `kind` is not usable
(e.g. a crop failure labelled 'demand'); it is written to the `effect` column and noted.
A new row version is written (ReplacingMergeTree): the original fields are kept as they are.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from datetime import date, datetime, timezone

import pandas as pd

MAX_DATE_GAP_DAYS = 45
STOP = {"the", "and", "of", "in", "on", "eu", "crisis", "event", "shock", "decline", "damage", "disruption"}
DATE_PATTERNS = [
    r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})',
    r'article:published_time"\s+content="(\d{4}-\d{2}-\d{2})',
    r'content="(\d{4}-\d{2}-\d{2})[^"]*"\s+property="article:published_time',
]


def fetch_page(url: str, timeout: float = 25.0) -> tuple[int, str]:
    import httpx

    r = httpx.get(
        url, timeout=timeout, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (compatible; source-check)"}
    )
    return r.status_code, r.text if "html" in r.headers.get("content-type", "html") else ""


def page_text(raw: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def page_date(raw: str) -> date | None:
    for pat in DATE_PATTERNS:
        m = re.search(pat, raw)
        if m:
            return date.fromisoformat(m.group(1))
    return None


def _date_strings(d: date) -> list[str]:
    return [
        d.isoformat(),
        f"{d.day} {d:%B %Y}",
        f"{d:%B} {d.day}, {d.year}",
        f"{d.day:02d}.{d.month:02d}.{d.year}",
        f"{d.day:02d}/{d.month:02d}/{d.year}",
    ]


def check(name: str, announced_on: date, status: int, raw: str) -> dict:
    """Pure check of one fetched page -> {status, note, source_published}."""
    if status != 200 or not raw:
        return {"status": "unverified", "note": f"page not available (HTTP {status})", "source_published": None}
    text = page_text(raw)
    low = text.lower()
    words = [w for w in name.lower().split("_") if len(w) > 2 and not w.isdigit() and w not in STOP]
    hits = [w for w in words if w[:6] in low]
    pub = page_date(raw)
    date_ok = (pub is not None and abs((pub - announced_on).days) <= MAX_DATE_GAP_DAYS) or any(
        s.lower() in low for s in _date_strings(announced_on)
    )
    topic_ok = len(hits) >= min(2, len(words))
    note = (
        f"HTTP 200; topic words found {hits} of {words}; page published {pub or 'n/a'}"
        f" vs announced_on {announced_on}" + ("" if date_ok else f" (gap > {MAX_DATE_GAP_DAYS} days, date not on page)")
    )
    return {"status": "verified" if topic_ok and date_ok else "unverified", "note": note, "source_published": pub}


def verify(
    since: date | None = None,
    names: list[str] | None = None,
    effects: dict[str, str] | None = None,
    dry_run: bool = False,
) -> list[dict]:
    from .. import db

    df = db.query_df("SELECT * FROM {db}.external_signals FINAL")
    for c in ("start_period", "end_period", "announced_on"):
        df[c] = pd.to_datetime(df[c]).dt.date
    if since:
        df = df[df["announced_on"] >= since]
    if names:
        df = df[df["name"].isin(names)]
    effects = effects or {}
    out, now = [], datetime.now(timezone.utc).replace(tzinfo=None)
    for r in df.to_dict("records"):
        try:
            code, raw = fetch_page(r["source_url"])
        except Exception as e:  # noqa: BLE001 - network error = unverified
            code, raw = 0, ""
            r["_err"] = f"{type(e).__name__}"
        res = check(r["name"], r["announced_on"], code, raw)
        r["verification_status"], r["source_published"] = res["status"], res["source_published"]
        note = res["note"] + (f"; fetch error {r.pop('_err')}" if "_err" in r else "")
        if r["name"] in effects:
            r["effect"] = effects[r["name"]]
            note += f"; effect set to '{effects[r['name']]}' by reviewer (kind '{r['kind']}' not usable)"
        r["verification_note"] = note
        r["created_at"] = now
        out.append(r)
    if out and not dry_run:
        db.insert_df("external_signals", pd.DataFrame(out))
    return [
        {
            k: str(v)
            for k, v in r.items()
            if k
            in (
                "name",
                "announced_on",
                "source_published",
                "verification_status",
                "effect",
                "verification_note",
                "source_url",
            )
        }
        for r in out
    ]


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "verify-signals":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp verify-signals", description="Check the source page of external signals")
    p.add_argument("--since", type=date.fromisoformat, default=None, help="only signals announced on/after")
    p.add_argument("--name", action="append", default=None)
    p.add_argument("--effect", action="append", default=[], help="NAME=supply|price|none (reviewer)")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    effects = dict(e.split("=", 1) for e in a.effect)
    bad = {v for v in effects.values() if v not in ("supply", "price", "none")}
    if bad:
        p.error(f"unknown effect(s) {bad}")
    from .. import db

    db.init_schema()
    for r in verify(a.since, a.name, effects, a.dry_run):
        print(json.dumps(r, ensure_ascii=False))
    return 0
