# BiscuitPilot — prévoir, puis prescrire

Approvisionnement en matières premières d'un biscuitier artisanal-industriel.
Cas d'usage **inspiré de la Biscuiterie de Quimper — toutes les ventes, fournisseurs et stocks sont des données synthétiques.**
Produit de démo : le petit biscuit chocolat-noisette.

- **Timestral** prévoit la demande (par canal) et le comportement des fournisseurs (prix, disponibilité, retards).
- **Mistral Vibe + Mistral Large 4** choisissent les variables à modéliser (validation uniquement), puis expliquent les achats proposés.
- **Agent H (computer use)** découvre des signaux externes (récolte de noisettes, cacao, grèves).
- **ClickHouse** stocke tout (chDB local en dev, ClickHouse Cloud en prod).
- **Langfuse** trace chaque run d'agent.
- **Rien n'est commandé sans approbation humaine** (outbox `purchase_orders`).

Voir `CONTRACTS.md` (interfaces) et `backend/biscuitpilot/config.py` (paramètres).

## Lancer
```bash
cp .env.example .env    # remplir les clés
cd backend && uv sync && uv run bp --help
```
