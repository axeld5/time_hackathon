"""
`bp` command. Each subcommand is implemented as `main(argv: list[str]) -> int` in its own module,
imported lazily, so branches can work in parallel without touching this file.
"""

from __future__ import annotations

import importlib
import sys

COMMANDS = {
    # data (branch feat/data)
    "generate": ("biscuitpilot.simulate.generate", "Génère les données synthétiques + réelles et les charge"),
    # forecasting + tuning (branch feat/forecast)
    "vars": ("biscuitpilot.tuner.cli", "Liste les variables disponibles pour une cible"),
    "experiment": ("biscuitpilot.tuner.cli", "Évalue un jeu de variables sur les folds de validation"),
    "history": ("biscuitpilot.tuner.cli", "Historique des expériences"),
    "freeze": ("biscuitpilot.tuner.cli", "Gèle la configuration d'une cible"),
    "tune": ("biscuitpilot.tuner.run", "Lance Vibe (Mistral Large 4) pour tuner une cible"),
    "backtest": ("biscuitpilot.backtest", "Backtest gelé sur le holdout (Noël 2025)"),
    "forecast": ("biscuitpilot.forecast.runner", "Prévision live avec les configs gelées"),
    # discovery (branch feat/forecast, milestone 2)
    "discover": ("biscuitpilot.discover.events", "Agent H : découverte de signaux externes"),
    # prescription + approvals (branch feat/prescribe-api)
    "propose": ("biscuitpilot.prescribe.procurement", "Propositions d'achat + explications Mistral"),
    "approve": ("biscuitpilot.approvals", "Approuver / modifier / refuser / exécuter une proposition"),
    "serve": ("biscuitpilot.api.main", "Lance l'API FastAPI"),
    # integration
    "run-all": ("biscuitpilot.pipeline", "Pipeline complet"),
}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in COMMANDS:
        print("usage: bp <command> [options]\n")
        for name, (_, help_) in COMMANDS.items():
            print(f"  {name:<11} {help_}")
        return 0 if not argv or argv[0] in ("-h", "--help") else 2
    module = importlib.import_module(COMMANDS[argv[0]][0])
    # modules serving several commands receive the command name as argv[0]
    return int(module.main(argv) or 0)


if __name__ == "__main__":
    sys.exit(main())
