# BiscuitPilot — frontend

Interface (en français) de BiscuitPilot : prévoir la demande, puis prescrire les achats de matières premières.
Next.js (App Router, TypeScript, Tailwind v4), graphiques **recharts**, carte **react-leaflet** + tuiles OpenStreetMap.

> Données synthétiques — cas d'usage inspiré de la Biscuiterie de Quimper.

## Pages

| Route | Contenu |
|---|---|
| `/` | Vue d'ensemble : KPI, demande totale P10–P90 vs N-1, demande par canal, risques matières |
| `/approvisionnement` | Tableau des matières (besoin, stock, en commande, couverture, risque) + propositions d'achat |
| `/approvisionnement/[materialId]` | Besoin vs stock projeté vs livraisons, prévisions fournisseurs (prix, retard, taux de service), propositions (Approuver / Modifier / Refuser, puis Exécuter → outbox) |
| `/fournisseurs` | Carte France/Europe colorée par risque + tableau (tendance prix, retard P50, taux de service P50) |
| `/backtest` | WAPE des 4 méthodes sur le holdout + courbe réel vs méthodes (Noël surligné) |
| `/experiences` | Par cible : configuration gelée, essais Vibe, variables retenues/écartées/jamais testées/découvertes, « Réintégrer », « Lancer une découverte (agent H) » |

Toutes les pages sont des composants client qui lisent l'API via `lib/api.ts` (SWR) ; l'UI ne suppose rien au-delà des formes JSON
de `CONTRACTS.md` (section « API HTTP »).

## Variables d'environnement

| Variable | Rôle |
|---|---|
| `NEXT_PUBLIC_API_URL` | Base de l'API FastAPI, ex. `http://localhost:8000` (le client ajoute `/api/...`). |
| `NEXT_PUBLIC_USE_MOCKS` | `1` force les mocks même si l'URL est définie. |

Sans `NEXT_PUBLIC_API_URL` (ou avec `NEXT_PUBLIC_USE_MOCKS=1`), l'application sert les **mocks** de `lib/mocks/` (mêmes formes
que le contrat) et affiche le badge « données de démonstration (mock) ». Les mutations (approuver, modifier, refuser, exécuter,
réintégrer une variable, découverte agent H) modifient un état en mémoire dans le navigateur : il est conservé pendant la
navigation, et réinitialisé au rechargement de la page. Les chiffres des mocks sont illustratifs.

Les variables `NEXT_PUBLIC_*` sont figées au build : rebuild après les avoir changées.

## Lancer

```bash
cd frontend
npm install
npm run dev                                          # mocks, http://localhost:3000
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev # contre l'API réelle
npm run build && npm start                           # production locale
npm run lint
```

L'API doit autoriser l'origine du frontend (CORS) puisque les appels partent du navigateur.

## Vercel

- Root directory : `frontend`, framework Next.js (détection auto), commande `npm run build`.
- Définir `NEXT_PUBLIC_API_URL` (URL publique HTTPS de l'API) dans les variables du projet ; sans elle, le déploiement tourne en mocks.
- Les tuiles OpenStreetMap ne nécessitent pas de clé (attribution affichée sur la carte) ; pour un trafic important, utiliser un fournisseur de tuiles dédié.

## Structure

```
app/                    routes (pages minces qui montent les vues)
components/views/       une vue par page
components/charts/      graphiques recharts (palette validée daltonisme, légendes + tableau de données)
components/             UI partagée (cartes, badges, ProposalCard, SupplierMap…)
lib/types.ts            types miroir du contrat JSON + interface ApiClient
lib/api.ts              client HTTP typé / bascule mocks
lib/hooks.ts            hooks SWR + polling des jobs
lib/mocks/              implémentation en mémoire du contrat
lib/reference.ts        libellés FR et référentiel utilisé par les mocks
lib/format.ts           formatage fr-FR (nombres, €, kg, dates)
```
