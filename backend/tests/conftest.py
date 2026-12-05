"""Test env: isolated chDB dir + bp_test_* database, no Mistral calls, no Langfuse export.

Must run before `biscuitpilot` is imported (config reads env at import time).
"""

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
os.environ["BP_DATABASE"] = os.environ.get("BP_TEST_DATABASE", "bp_test_api")
os.environ["BP_CHDB_PATH"] = str(BACKEND / "data" / "chdb_pytest")   # never the dev dir a `bp serve` may hold
os.environ["BP_STORAGE"] = "local"
os.environ["MISTRAL_API_KEY"] = ""             # explain.py falls back to templates
os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
sys.path.insert(0, str(BACKEND / "tests"))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _fake_trace_url(monkeypatch):
    from biscuitpilot import tracing
    monkeypatch.setattr(tracing, "trace_url", lambda tid: f"https://langfuse.test/trace/{tid}" if tid else None)


@pytest.fixture(scope="session")
def fixture_db():
    """Fixture database + one proposal run (template explanations)."""
    import fixtures_prescribe
    from biscuitpilot import config
    from biscuitpilot.prescribe import procurement

    fixtures_prescribe.build()
    df = procurement.propose("test-run", config.LIVE_DECISION, explain=False)
    assert len(df) > 0
    return df
