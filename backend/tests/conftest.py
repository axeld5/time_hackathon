"""Test setup shared by all suites: isolated chDB directory, no Mistral calls, no Langfuse export.

Must run before `biscuitpilot` is imported (config reads env at import time). Each suite uses its
own test database; `config.DATABASE` is switched per test module (everything reads it at call time).
"""

import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
os.environ["BP_DATABASE"] = "bp_test_forecast"
os.environ["BP_STORAGE"] = "local"
# never the dev dir a `bp serve` may hold
os.environ.setdefault("BP_CHDB_PATH", tempfile.mkdtemp(prefix="bp-chdb-test-"))
os.environ["BP_REPORTS_DIR"] = tempfile.mkdtemp(prefix="bp-reports-test-")  # never the committed reports/
os.environ["MISTRAL_API_KEY"] = ""  # explain.py falls back to templates
os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
os.environ.pop("BP_SESSION_ID", None)
sys.path.insert(0, str(BACKEND / "tests"))

import pytest  # noqa: E402

PRESCRIBE_MODULES = {"test_needs_procurement", "test_approvals_api", "test_resources_api", "test_cloud_path"}
DATA_MODULES = {"test_data"}
EXPLORE_MODULES = {"test_explore"}  # derives, freezes and searches: its own copy of the forecast fixture


def _use_database(name: str) -> None:
    from biscuitpilot import config

    config.DATABASE = name
    os.environ["BP_DATABASE"] = name  # subprocesses (bp experiment, …) follow the same database


def _database_for(module_name: str) -> str:
    short = module_name.rsplit(".", 1)[-1]
    if short in PRESCRIBE_MODULES:
        return "bp_test_api"
    if short in DATA_MODULES:
        return "bp_test_data"
    if short in EXPLORE_MODULES:
        return "bp_test_explore"
    return "bp_test_forecast"


@pytest.fixture(autouse=True)
def _per_suite_database(request):
    _use_database(_database_for(request.module.__name__))
    yield


@pytest.fixture(autouse=True)
def _fake_trace_url(monkeypatch):
    from biscuitpilot import tracing

    monkeypatch.setattr(tracing, "trace_url", lambda tid: f"https://langfuse.test/trace/{tid}" if tid else None)


# ---------------------------------------------------------------- forecast suite
@pytest.fixture(scope="session")
def loaded_db():
    import fixtures

    _use_database("bp_test_forecast")
    return fixtures.load()


# ---------------------------------------------------------------- prescribe/API suite
@pytest.fixture(scope="session")
def fixture_db():
    """Fixture database + one proposal run (template explanations)."""
    import fixtures_prescribe

    from biscuitpilot import config
    from biscuitpilot.prescribe import procurement

    _use_database("bp_test_api")
    fixtures_prescribe.build()
    df = procurement.propose("test-run", config.LIVE_DECISION, explain=False)
    assert len(df) > 0
    return df
