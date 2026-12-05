"""Test setup: an isolated chDB directory + database `bp_test_forecast` filled with tests/fixtures.py.
Langfuse tracing is disabled in tests."""

import os
import sys
import tempfile
from pathlib import Path

os.environ["BP_DATABASE"] = "bp_test_forecast"
os.environ.setdefault("BP_CHDB_PATH", tempfile.mkdtemp(prefix="bp-chdb-test-"))
os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
os.environ.pop("BP_SESSION_ID", None)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def loaded_db():
    import fixtures

    return fixtures.load()
