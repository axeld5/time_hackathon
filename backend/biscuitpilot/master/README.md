# Master data

- `items.csv`: manufactured items. `choc_hazelnut_biscuit` (`finished`, planned in tonnes), `shell` and
  `filling` (`semi`). Purchased materials (`material`) come from `materials.csv`.
- `bom.csv`: the recipe as a tree (directed acyclic graph). One row = one link `output_code <- input_code`
  with `ratio` = quantity of input per unit of output (a mass fraction: kg of input per kg of output,
  losses included). Shared ingredients (palm oil, fat-reduced cocoa, soy lecithin, vanillin) appear under
  both the shell and the filling; the explosion sums them.
- `materials.csv`: purchased materials: English name, purchase unit (kg), the HS6 product code of their
  French import flows (Eurostat Comext), shelf life (months), holding cost (% of value per month), a
  default minimum order and a reference price (EUR/kg) used only when no import unit value exists.
  Shelf life, holding cost, minimum order and reference price are **synthetic**.
  `nace` is the NACE Rev. 2 industry (Eurostat production index `sts_inpr_m`) that best describes the
  supply side of the material; it feeds the per-flow covariates `matched_sector_fr` / `matched_sector_origin`
  (see the mapping below).
- `countries.csv`: ISO2 code, English name and approximate centroid of the origin countries (for the map
  and the synthetic lead time). A partner missing from this file is skipped by the loader (it says so).
- `supplier_companies.csv`: a **fictional** company name for a supplier id (`<material_id>__<ISO2>`). The
  loader shows it as "<company> — <country> (fictional company)". Only the displayed name changes:
  volumes, prices, the map position and the lead time still come from the country's import flow. A supplier
  without a row keeps its "<material> — <country> (import flow)" label. Some companies supply several
  materials. No name is meant to match a real firm.

Material needs are computed by back-propagation through the tree (`biscuitpilot.prescribe.bom.explode`), in tonnes of
finished product, then converted to each material's unit. These files seed the `items`, `bom` and
`materials` tables; at run time the code reads the database.

## The recipe (per tonne of finished biscuit)

1 t of biscuit = **600 kg of shell + 400 kg of filling**.

| Shell (600 kg) | kg | | Filling (400 kg) | kg |
|---|---:|---|---|---:|
| wheat flour | **325** | | sugar | 200 |
| cane sugar | **85** | | palm oil | 81.8 |
| palm oil | 98 | | hazelnuts | **52** |
| palm kernel oil | 25 | | skimmed milk powder | 34.8 |
| lactose | 18 | | fat-reduced cocoa | 29.6 |
| wheat bran | 14 | | soy lecithin | 1.75 |
| milk powder | 11 | | vanillin | 0.05 |
| honey | 8 | | | |
| raising agents | 4.5 | | | |
| malted barley flour | 3 | | | |
| fat-reduced cocoa | 2.5 | | | |
| salt | 2 | | | |
| malt extract (barley/maize) | 2 | | | |
| wheat starch | 1.5 | | | |
| soy lecithin | 0.4 | | | |
| vanillin | 0.1 | | | |

**Published by the maker** (bold): 40 % filling, 32.5 % wheat flour, 8.5 % cane sugar, and 13 % hazelnuts
within the filling (= 52 kg per tonne). **Everything else is completed for the demo**: plausible
quantities that sum to 600 kg and 400 kg, not the maker's recipe.

Ratios in `bom.csv` are per unit of output: finished -> shell 0.6, finished -> filling 0.4,
shell -> wheat_flour 325/600, filling -> hazelnuts 52/400, etc.

`malt_extract` has no clean HS6 code, hence no public import flow: it gets one synthetic domestic
supplier and its reference price. `cane_sugar` and `sugar` share HS6 170199 (refined sugar; the code
does not separate cane from beet), so they share the same import flows.

## Material -> NACE sector (`materials.csv`, column `nace`)

The most specific NACE code that describes who produces the material. When Eurostat does not publish
that code for a country (confidentiality, small industries), the forecaster falls back to its parent
code by truncation (`C1061` -> `C106` -> `C10`) at forecast time, using only data published by the decision.

| material(s) | nace | industry |
|---|---|---|
| wheat_flour, wheat_bran | C1061 | grain mill products (flour; bran is a milling by-product) |
| wheat_starch | C1062 | starches and starch products |
| malted_barley_flour, malt_extract | C1106 | malt (HS 110710 is malt) |
| cane_sugar, sugar | C1081 | sugar |
| fat_reduced_cocoa | C1082 | cocoa, chocolate and sugar confectionery |
| palm_oil, palm_kernel_oil, soy_lecithin | C1041 | oils and fats (lecithin is a by-product of oil refining) |
| milk_powder, skimmed_milk_powder, lactose | C1051 | dairies and cheese making (lactose comes from whey) |
| hazelnuts | C1039 | other processing and preserving of fruit and vegetables (shelling of nuts) |
| honey | C1089 | other food products n.e.c. |
| raising_agents | C2013 | other inorganic basic chemicals (sodium bicarbonate) |
| vanillin | C2014 | other organic basic chemicals |
| salt | B0893 | extraction of salt |

These are judgement calls on public classifications, not company data.
