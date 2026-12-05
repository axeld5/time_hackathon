# Démo éclair — Control Tower

Une commande, données de démo, sans backend ni clé API.

```bash
cd frontend
npm run demo            # rebuild (~30 s) puis serveur sur http://localhost:3077/control-tower
npm run demo -- --fast  # relance en ~3 s en réutilisant le dernier build de démo
```

Le script libère le port s'il est occupé, rebuild avec les données de démo (`NEXT_PUBLIC_USE_MOCKS=1`), lance le serveur
et vérifie que chaque page répond en 200. `Ctrl+C` arrête le serveur. Autre port : `npm run demo -- --port 4000`.

## En cas de problème pendant la démo

| Symptôme | Que faire |
|---|---|
| Page blanche, « This page could not be found », erreur `ChunkLoadError` | Ancien serveur ou ancien build : `npm run demo` (sans `--fast`), puis recharger la page avec Ctrl+Shift+R. |
| `EADDRINUSE`, port 3077 occupé | `npm run demo` libère le port tout seul. Sinon : `npm run demo -- --port 4000`. |
| Les chiffres ne sont pas ceux de la démo, ou erreurs réseau | Un `.env.local` pointe vers une API : `npm run demo` force les données de démo, quel que soit `.env.local`. |
| Je ne sais pas si le serveur tourne | Dans un autre terminal : `npm run demo -- --check`. |
| Les décisions approuvées ont disparu | Normal : elles restent en mémoire, un rechargement remet la file à zéro (utile pour rejouer la démo). |
| Fond de carte absent sur `/suppliers` | Les tuiles OpenStreetMap demandent Internet ; le reste de l'app fonctionne hors ligne. |

Avant de monter sur scène : `npm run demo`, ouvrir l'onglet, puis le laisser tourner. En secours : `npm run demo -- --fast`.

## Le parcours (3 minutes)

1. **Grille** — « 3 of 19 ingredients need a decision ». Une ligne par ingrédient, une colonne par question
   (stock & prix, fournisseurs, agents, action) ; orange = agir, jaune = surveiller. 826 k€ de coût de l'inaction,
   575 k€ récupérables en renégociation.
2. **Hazelnuts** (clic sur la ligne) — la même bande de cellules que dans la grille. Fournisseur le plus faible :
   Karadeniz Fındık, note E.
3. **Diagnosis** sur « Cover January hazelnuts from Tre Colline » — ce qui s'est passé, pourquoi c'est important,
   à quel point on est sûrs ; les signaux marché trouvés par les agents ; ce qui sera commandé (3 propositions, 1,74 M€).
4. **Approve** (bouton orange : c'est lui qui crée la commande) — l'onglet Decisions passe de 6 à 5.
5. **Karadeniz Fındık** (ligne du comparatif fournisseurs) — fiche fournisseur : 60 % livré contre 95 % au contrat,
   +6,1 % au-dessus du prix marché Eurostat, 388 k€ récupérables, leviers de négociation, fournisseur de repli,
   brief à copier.
6. **Un indicateur** (bloc « Indicators in its forecast ») — preuve d'utilité : estimation de récolte turque,
   en avance de 2 mois, −3,1 points d'erreur de prévision, 3 validations sur 3.
7. **Decisions** — la file complète, ce qui reste ouvert et ce qui a été décidé pendant la séance.

Les fournisseurs sont des entreprises fictives ; leur comportement vient des vrais flux d'import Eurostat de leur pays.
Les signaux, indicateurs et décisions de la Control Tower sont des maquettes (`lib/intel`).
