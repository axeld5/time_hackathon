"""
One-shot layout restructure (file moves + import rewrites), kept so it can be re-run after a rebase
instead of hand-merging the moves:

    git checkout <rebased branch without the restructure commit>
    python scripts/restructure.py && git add -A && git commit -m "Layout: ..."

Rule: cross-cutting infrastructure stays flat in the package (config, db, refdata, context, tracing,
cli, master/); every domain module lives in its domain package.

    biscuitpilot/publicdata.py -> biscuitpilot/ingest/eurostat.py
    biscuitpilot/backtest.py   -> biscuitpilot/forecast/backtest.py
    biscuitpilot/report.py     -> biscuitpilot/forecast/report.py
    biscuitpilot/approvals.py  -> biscuitpilot/prescribe/approvals.py
    biscuitpilot/bom.py        -> biscuitpilot/prescribe/bom.py
    real_data/{observations_production,observations_imports}.csv, SOURCES.md -> datasets/eurostat/
    real_data/* (the rest: exploration notes, charts, SQL)                    -> analysis/eurostat_exploration/

Every rewrite is an exact string replacement that must match: the script stops at the first one
that does not (the source changed: update the table below).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = "backend/biscuitpilot"

MOVES = [
    (f"{PKG}/publicdata.py", f"{PKG}/ingest/eurostat.py"),
    (f"{PKG}/backtest.py", f"{PKG}/forecast/backtest.py"),
    (f"{PKG}/report.py", f"{PKG}/forecast/report.py"),
    (f"{PKG}/approvals.py", f"{PKG}/prescribe/approvals.py"),
    (f"{PKG}/bom.py", f"{PKG}/prescribe/bom.py"),
    ("real_data/observations_production.csv", "datasets/eurostat/observations_production.csv"),
    ("real_data/observations_imports.csv", "datasets/eurostat/observations_imports.csv"),
    ("real_data/SOURCES.md", "datasets/eurostat/SOURCES.md"),
    ("real_data", "analysis/eurostat_exploration"),   # whatever is left
]

NEW_FILES = {f"{PKG}/ingest/__init__.py": ""}

# file -> [(old, new), ...]; paths are the NEW locations
REWRITES: dict[str, list[tuple[str, str]]] = {
    f"{PKG}/ingest/eurostat.py": [
        ("from . import bom, config, db, refdata", "from .. import config, db, refdata\nfrom ..prescribe import bom"),
        ("the CSV snapshots in real_data/ are read", "the CSV snapshots in datasets/eurostat/ are read"),
        ("config.REAL_DATA_DIR / \"observations_production.csv\"", "config.DATASETS_DIR / \"observations_production.csv\""),
        ("config.REAL_DATA_DIR / \"observations_imports.csv\"", "config.DATASETS_DIR / \"observations_imports.csv\""),
        ("(real_data CSV)", "(datasets/eurostat CSV)"),
        ("read the CSV snapshots in real_data/ only", "read the CSV snapshots in datasets/eurostat/ only"),
    ],
    f"{PKG}/forecast/backtest.py": [
        ("from . import config, db, tracing\nfrom .forecast import features, metrics, runner\n"
         "from .forecast import folds\nfrom .forecast.folds import as_date",
         "from .. import config, db, tracing\nfrom . import features, folds, metrics, runner\nfrom .folds import as_date"),
    ],
    f"{PKG}/forecast/report.py": [
        ("from . import approvals, config, db\nfrom .forecast import features\nfrom .tuner import cli",
         "from .. import config, db\nfrom ..prescribe import approvals\nfrom ..tuner import cli\nfrom . import features"),
    ],
    f"{PKG}/prescribe/approvals.py": [("from . import db, refdata, tracing", "from .. import db, refdata, tracing")],
    f"{PKG}/prescribe/bom.py": [
        ("from . import refdata", "from .. import refdata"),
        ("MASTER_DIR = Path(__file__).resolve().parent / \"master\"",
         "MASTER_DIR = Path(__file__).resolve().parents[1] / \"master\""),
        ("    from . import db", "    from .. import db"),
    ],
    f"{PKG}/prescribe/needs.py": [
        ("from .. import bom, config, refdata", "from .. import config, refdata\nfrom . import bom"),
        ("`biscuitpilot.bom.explode`", "`biscuitpilot.prescribe.bom.explode`"),
    ],
    f"{PKG}/simulate/company.py": [
        ("from .. import bom, config, db, refdata", "from .. import config, db, refdata\nfrom ..prescribe import bom"),
    ],
    f"{PKG}/simulate/README.md": [("`biscuitpilot/publicdata.py`", "`biscuitpilot/ingest/eurostat.py`")],
    f"{PKG}/master/README.md": [("`biscuitpilot.bom.explode`", "`biscuitpilot.prescribe.bom.explode`")],
    f"{PKG}/tuner/run.py": [
        ("        from .. import report", "        from ..forecast import report"),
        ("re.compile(r\"real_data|data/raw\")", "re.compile(r\"real_data|datasets/|analysis/|data/raw\")"),
    ],
    f"{PKG}/api/main.py": [
        ("from .. import approvals, config, db, refdata", "from .. import config, db, refdata\nfrom ..prescribe import approvals"),
    ],
    f"{PKG}/api/views.py": [
        ("from .. import approvals, config, db, refdata", "from .. import config, db, refdata\nfrom ..prescribe import approvals"),
    ],
    f"{PKG}/config.py": [
        ("(biscuitpilot/publicdata.py)", "(biscuitpilot/ingest/eurostat.py)"),
        ("REAL_DATA_DIR = REPO_ROOT / \"real_data\"  # CSV snapshots of the public data (offline fallback)",
         "DATASETS_DIR = REPO_ROOT / \"datasets\" / \"eurostat\"  # CSV snapshots of the public data (offline fallback)"),
    ],
    f"{PKG}/cli.py": [
        ("\"biscuitpilot.publicdata\"", "\"biscuitpilot.ingest.eurostat\""),
        ("\"biscuitpilot.backtest\"", "\"biscuitpilot.forecast.backtest\""),
        ("\"biscuitpilot.report\"", "\"biscuitpilot.forecast.report\""),
        ("\"biscuitpilot.approvals\"", "\"biscuitpilot.prescribe.approvals\""),
    ],
    "backend/tests/fixtures.py": [
        ("from biscuitpilot import config, db, publicdata, refdata  # noqa: E402",
         "from biscuitpilot import config, db, refdata  # noqa: E402\n"
         "from biscuitpilot.ingest import eurostat as publicdata  # noqa: E402"),
    ],
    "backend/tests/test_data.py": [
        ("from biscuitpilot import config, publicdata, refdata",
         "from biscuitpilot import config, refdata\nfrom biscuitpilot.ingest import eurostat as publicdata"),
        ("config.REAL_DATA_DIR / \"observations_imports.csv\"", "config.DATASETS_DIR / \"observations_imports.csv\""),
    ],
    "backend/tests/test_backtest.py": [
        ("from biscuitpilot import backtest, config, db",
         "from biscuitpilot import config, db\nfrom biscuitpilot.forecast import backtest"),
    ],
    "backend/tests/test_report.py": [
        ("from biscuitpilot import config, report", "from biscuitpilot import config\nfrom biscuitpilot.forecast import report"),
    ],
    "backend/tests/test_approvals_api.py": [
        ("from biscuitpilot import approvals, config, db, refdata",
         "from biscuitpilot import config, db, refdata\nfrom biscuitpilot.prescribe import approvals"),
    ],
    "backend/tests/test_bom.py": [("from biscuitpilot import bom", "from biscuitpilot.prescribe import bom")],
    "backend/tests/test_needs_procurement.py": [
        ("from biscuitpilot import bom, config, refdata",
         "from biscuitpilot import config, refdata\nfrom biscuitpilot.prescribe import bom"),
    ],
    "analysis/eurostat_exploration/README.md": [
        ("Exact dataset ids, filters and codes are in [SOURCES.md](SOURCES.md).",
         "Exact dataset ids, filters and codes are in [SOURCES.md](../../datasets/eurostat/SOURCES.md). The two\n"
         "`observations_*.csv` files moved to `datasets/eurostat/`: `bp load-eurostat --offline` reads them."),
        ("keep `real_data/` out of what it can read.", "keep `analysis/` and `datasets/` out of what it can read."),
        ("python real_data/plot_data.py", "python analysis/eurostat_exploration/plot_data.py"),
    ],
}

HEADER_SQL = ("-- STANDALONE EXPLORATION SCHEMA, not the application schema (that one is\n"
              "-- backend/biscuitpilot/migrations/, dumped to schemas/clickhouse.sql).\n")


def git(*args: str) -> None:
    subprocess.run(["git", *args], cwd=ROOT, check=True)


def main() -> int:
    for src, dst in MOVES:
        if not (ROOT / src).exists():
            sys.exit(f"missing {src}: already restructured?")
        (ROOT / dst).parent.mkdir(parents=True, exist_ok=True)
        git("mv", src, dst)
    for path, text in NEW_FILES.items():
        (ROOT / path).write_text(text)
    for path, pairs in REWRITES.items():
        f = ROOT / path
        s = f.read_text()
        for old, new in pairs:
            if s.count(old) != 1:
                sys.exit(f"{path}: expected exactly one match for {old!r}, found {s.count(old)}")
            s = s.replace(old, new)
        f.write_text(s)
    sql = ROOT / "analysis/eurostat_exploration/sql/schema.sql"
    sql.write_text(HEADER_SQL + sql.read_text())
    print("restructured; now run the tests and commit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
