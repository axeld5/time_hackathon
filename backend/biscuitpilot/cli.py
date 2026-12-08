"""
`bp` command. Each subcommand is implemented as `main(argv: list[str]) -> int` in its own module,
imported lazily.
"""

from __future__ import annotations

import importlib
import sys

COMMANDS = {
    # database
    "db": ("biscuitpilot.dbadmin", "Schema migrations, status, schema dump, push local -> ClickHouse Cloud"),
    # data
    "load-eurostat": ("biscuitpilot.ingest.eurostat", "Load the real public data (Eurostat, FRED) + master data"),
    "generate": ("biscuitpilot.simulate.company", "Generate the synthetic company layer (sales, stock, orders)"),
    # forecasting + tuning
    "vars": ("biscuitpilot.tuner.cli", "List the candidate variables of a target"),
    "screen-vars": ("biscuitpilot.screening", "Pre-screen the candidate catalogue for a target (no LLM)"),
    "search-vars": ("biscuitpilot.screening", "Search the screened candidate catalogue (tuner tool)"),
    "experiment": ("biscuitpilot.tuner.cli", "Evaluate a variable set on the validation folds"),
    "ablate": ("biscuitpilot.tuner.cli", "Drop-one ablation of a variable set on the validation folds"),
    "history": ("biscuitpilot.tuner.cli", "Experiment history"),
    "freeze": ("biscuitpilot.tuner.cli", "Freeze the configuration of a target (margin rule enforced)"),
    "sql": ("biscuitpilot.tuner.sandbox", "Read-only SQL over the tuner's sandbox (data before the holdout)"),
    "derive": ("biscuitpilot.forecast.derived", "Define a derived candidate variable (lag, yoy, ratio, ...)"),
    "search": ("biscuitpilot.tuner.search", "Forward selection + backward pruning of a variable set (validation)"),
    "job": ("biscuitpilot.tuner.worker", "Status / result of an async tuner job (through `bp worker` only)"),
    "worker": ("biscuitpilot.tuner.worker", "Serve the tuner tools from one process (model, DB, caches)"),
    "tune": ("biscuitpilot.tuner.run", "Run Vibe (Mistral Large 4) to tune a target"),
    "loop": ("biscuitpilot.tuner.loop", "Screen, tune (Vibe), eval and report for several targets"),
    "eval": ("biscuitpilot.forecast.holdout", "Score a variable set on the holdout (never shown to the tuner)"),
    "leaderboard": ("biscuitpilot.tuner.leaderboard", "Rank the tuning runs: validation vs holdout"),
    "backtest": ("biscuitpilot.forecast.backtest", "Backtest the frozen configs on the holdout (4 methods)"),
    "forecast": ("biscuitpilot.forecast.runner", "Live forecast with the frozen configurations"),
    "variables-report": ("biscuitpilot.forecast.report", "Write reports/variables.md: variables studied and retained"),
    # discovery
    "discover": ("biscuitpilot.discover.events", "H agent: discover external signals"),
    "fetch-series": ("biscuitpilot.discover.fetch", "H agent: find, download and register a public series"),
    "verify-signals": ("biscuitpilot.discover.verify", "Check the source pages of external signals (event overlay)"),
    # prescription + approvals
    "propose": ("biscuitpilot.prescribe.procurement", "Purchase proposals + Mistral explanations"),
    "approve": ("biscuitpilot.prescribe.approvals", "Approve / modify / reject / execute a proposal"),
    "serve": ("biscuitpilot.api.main", "Start the FastAPI backend"),
    "openapi": ("biscuitpilot.api.main", "Write the API contract to schemas/openapi.json"),
}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in COMMANDS:
        print("usage: bp <command> [options]\n")
        for name, (_, help_) in COMMANDS.items():
            print(f"  {name:<14} {help_}")
        return 0 if not argv or argv[0] in ("-h", "--help") else 2
    module = importlib.import_module(COMMANDS[argv[0]][0])
    # modules serving several commands receive the command name as argv[0]
    return int(module.main(argv) or 0)


if __name__ == "__main__":
    sys.exit(main())
