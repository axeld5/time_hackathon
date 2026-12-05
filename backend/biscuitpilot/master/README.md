# Données de référence (master data)

- `items.csv` : articles fabriqués (`finished` = vendu, `semi` = semi-fini). Les matières achetées
  (`material`) viennent de `config.MATERIALS` (attributs d'achat : unité, conservation, coût de stockage).
- `bom.csv` : nomenclature sous forme d'arbre (graphe orienté sans cycle). Une ligne = un lien
  `output_code ← input_code` avec `ratio` = quantité d'entrée par unité de sortie, **pertes et
  rendements inclus** dans le ratio.

Les besoins en matières se calculent par rétropropagation dans l'arbre (`biscuitpilot.bom.explode`) :
on part de la demande des articles finis et on descend niveau par niveau, dans l'ordre topologique.
Ces fichiers amorcent les tables `items` et `bom` ; en exécution, le code lit la base.
