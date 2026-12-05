# Simulateur BiscuitPilot (branche data)

> **Données synthétiques.** Les ventes, fournisseurs, stocks, commandes et livraisons sont
> **inventés**. Le cas d'usage est *inspiré* de la Biscuiterie de Quimper ; aucun chiffre ne
> provient de l'entreprise. Les 13 fournisseurs sont fictifs.
>
> Ce dossier est destiné aux humains. Les agents (Vibe, agent H) **ne lisent pas** ce dossier
> ni la base `{db}_truth` : ils doivent redécouvrir les mécanismes à partir des données visibles
> et du web.

Principe : on fabrique l'**environnement**, pas les résultats. Des mécanismes cachés génèrent la
demande et le comportement fournisseurs ; le tuner et l'agent de découverte doivent les retrouver.

```
uv run bp generate [--reset] [--database NOM] [--refresh-real]
```

- `--reset` supprime et recrée `NOM` et `NOM_truth` (y compris les sorties des agents).
- Sans `--reset`, seules les tables du simulateur sont vidées puis réécrites
  (les prévisions, expériences, signaux externes, propositions… sont conservés).
- `--refresh-real` re-télécharge FRED / Open-Meteo (sinon le cache `backend/data/raw/` est utilisé :
  la génération est alors entièrement déterministe, graine `config.SEED`).

## Fichiers

| Fichier | Rôle |
|---|---|
| `realdata.py` | Données réelles (FRED, Open-Meteo) + calendrier visible |
| `_truth.py` | Mécanismes cachés : demande, prix/délais/taux de service, événements |
| `generate.py` | Assemble le monde, simule la politique d'achat naïve, écrit les tables |

## Ce qui est réel

| Donnée | Source | Table |
|---|---|---|
| Indices cacao, sucre, blé (mensuels, 2022-01 → dernier mois publié) | FRED `PCOCOUSDM`, `PSUGAISAUSDM`, `PWHEAMTUSDM` (sans clé) | `real_indices` |
| Météo Quimper (47.996, −4.102) : température moyenne, pluie cumulée, vent max moyen, agrégés par semaine (lundi) | Open-Meteo archive (ERA5), licence CC BY 4.0 | `weekly_features` (`temperature_quimper`, `rain_quimper`, `wind_quimper`) |
| Vacances scolaires zone B (académie de Rennes) 2022-2027 | data.education.gouv.fr (`fr-en-calendrier-scolaire`), codées en dur | `weekly_features` (`school_holidays_b`) |
| Date de Pâques | calcul (algorithme grégorien) | `weekly_features` (`easter`) |

Si l'archive Open-Meteo n'a pas encore les derniers jours, ils sont complétés par la climatologie
(moyenne lissée par jour de l'année) et une note est affichée dans le résumé de `bp generate`.
Les indices FRED sont maintenus constants après le dernier mois publié.

## Ce qui est visible mais synthétique

- `christmas_season` : rampe 0→1 à partir de mi-novembre, pic la semaine avant celle de Noël,
  0,7 la semaine de Noël, 0,15 la suivante.
- `summer_tourism` : juillet–août = 1, juin/septembre = 0,4.
- `gms_promo` : calendrier de promotions GMS planifiées (~6 semaines/an), connu à l'avance.
- `list_price` : prix catalogue €/kg : 13,00 (2023), +4 % (2024), +7 % (2025, après le choc cacao),
  +3 % (2026), +2 % (2027).
- `winter` : décembre–février = 1.
- `social_mentions` : **bruit pur** (AR(1)), aucun effet. Variable leurre.
- Les variables « connues » (calendrier) couvrent HISTORY_START → LIVE_DECISION + 26 semaines ;
  les variables « passées » (météo, mentions) s'arrêtent à HISTORY_END.

## Mécanismes cachés (`_truth.py`)

### Demande (kg/semaine, par canal)

Niveaux de base : GMS Grand Ouest 2500, épiceries fines 900, boutiques 700, e-commerce 400, export 500.

| Effet | Détail |
|---|---|
| Noël | multiplicateur au pic : épiceries ×2,5, e-commerce ×3, boutiques ×1,8, GMS ×1,6, export ×1,4 (proportionnel à `christmas_season`) |
| Été | boutiques ×2,2 (`summer_tourism`=1), épiceries ×1,05, e-commerce ×0,9 |
| Pâques | ×1,3 (proportionnel à `easter`) |
| Promo GMS | GMS ×1,5 la semaine de promo, ×0,9 la semaine suivante ; recette −20 % sur la promo |
| Prix | élasticité −1,2 par rapport au prix 2023 (13 €/kg) |
| Chaleur | semaine à température moyenne > 22 °C : −10 % (biscuit chocolaté) |
| Vacances zone B | boutiques +15 % × fraction de la semaine en vacances |
| Pluie | boutiques −8 % si cumul hebdo > 35 mm |
| Tendance | e-commerce +8 %/an, export +10 %/an, épiceries +2 %/an, boutiques +1 %/an, GMS stable |
| Bruit | log-normal, σ = 8 % |
| **Aucun effet** | vent, mentions réseaux sociaux |

Les ventes = la demande, sauf ventes perdues modérées quand une matière manque (60 % du manque
est rattrapé par le stock de produits finis / substitutions). Avec la graine actuelle, seules
4 semaines de décembre 2025 perdent des ventes (rupture de noisettes après le gel).
La vraie demande (historique + horizon, météo future = climatologie) est dans `{db}_truth.true_demand`.

### Fournisseurs

- **Prix** = base €/unité (farine 0,55, beurre 7,5, sucre 0,85, chocolat 6,5, noisettes 9,0,
  œufs 3,2, sachets 0,04, cartons 0,35) × facteur indice × marge fournisseur (écarts de quelques %
  entre les deux fournisseurs d'une matière ; Piémont +12 %, Turquie −8 %) × événements × bruit AR(1).
  - Farine : blé FRED décalé de 2 mois, transmission 35 %.
  - Sucre : sucre FRED décalé de 2 mois, transmission 50 %.
  - Chocolat : cacao FRED décalé de **2 mois (Rhône) / 3 mois (Basque)**, transmission 45 %
    (référence = moyenne 2023).
  - Beurre : +3 %/an, petite saisonnalité hivernale. Œufs, noisettes, emballages : dérive lente.
- **Délais** (jours de retard vs date promise) : Bretagne ~0,5 j, reste de la France ~1 j,
  Piémont ~2 j, Turquie ~4 j ; + hiver (0,4 à 1,2 j) ; + grèves ; + bruit.
- **Taux de service** : 0,93–0,98 de base ; baisse avec le cacao cher (chocolat), le gel (noisettes),
  la flambée du beurre, les grèves.
- **Capacité** (`available_qty`) = 1,6 × part moyenne de notre besoin × taux de service.

### Événements cachés (`{db}_truth.true_events`)

| Nom | Période | Portée | Effet | Réel ? |
|---|---|---|---|---|
| `gel_noisettes_turquie_2025` | 2025-08-04 → 2026-06-29 (récolte d'août après le gel d'avril 2025) | `noisettes_turquie` | taux de service ~45 %, +1,5 j de délai | réel (gel d'avril 2025), ampleur synthétique |
| `gel_noisettes_turquie_2025_prix_tr` | idem | `noisettes_turquie` | prix +60 % | idem |
| `gel_noisettes_turquie_2025_prix_piemont` | idem | `noisettes_piemont` | prix +35 %, taux de service ×0,85 | idem |
| `greve_retraites_2023` | 2023-03-06 → 2023-03-27 | Turquie +8 j, Piémont +6 j, chocolatiers +5 j | délai (moitié la semaine suivante), taux de service ×0,92 | réel (grèves retraites, ports), ampleur synthétique |
| `greve_portuaire_2025` | 2025-10-06 → 2025-10-20 | Turquie +7 j, Piémont +6 j, chocolatiers +5 j | idem | **synthétique** |
| `festival_cornouaille_AAAA` | semaines du 17/07/2023, 22/07/2024, 21/07/2025, 20/07/2026 | `boutiques` | +40 % | réel (Festival de Cornouaille, Quimper) |
| `choc_cacao` | toute la période | `chocolat` | prix suit le cacao FRED avec 2–3 mois de retard | réel (indice FRED) ; apprenable via `cocoa_index` |
| `flambee_beurre_2025` | 2025-09-15 → 2025-12-22 (rampes de 4 semaines) | `beurre` | prix jusqu'à +35 %, taux de service ×0,9 | **synthétique** |

Ces noms n'apparaissent **jamais** dans `weekly_features` ni dans `external_signals`
(vérifié par `tests/test_simulate.py`). Seul l'agent H peut les « découvrir » sur le web et les
écrire dans `external_signals`.

## Historique d'achat de l'entreprise (politique naïve)

Chaque semaine : réception des livraisons, production = ventes, puis commande
« order-up-to » : cible = moyenne des besoins des 4 dernières semaines × (délai nominal max + 1 semaine
de revue + 1,5 semaine de sécurité) ; quantité = cible − (stock + en-cours), répartie 50/50 entre les
deux fournisseurs, arrondie au minimum de commande. La livraison arrive à la semaine promise + retard
simulé, avec une quantité = commandée × taux de service. Le reliquat n'est jamais livré.

Tables produites : `deliveries` (promise vs reçue, commandé vs livré, prix), `material_stock`
(stock de fin de semaine), `open_orders` (commandes non reçues à HISTORY_END ; `expected_week` =
semaine promise, au plus tôt LIVE_DECISION). Dans `deliveries`, les commandes encore ouvertes ont
`received_week = NULL` et `qty_delivered = 0`.

## Limites connues

- Une seule usine, un seul produit ; la production est supposée égale aux ventes de la semaine.
- Pas de péremption des matières (beurre, œufs) dans la simulation des stocks.
- Les ampleurs des événements réels sont choisies à la main, pas calibrées.
