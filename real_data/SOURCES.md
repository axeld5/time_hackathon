# Sources

Both datasets come from Eurostat's public API, with no account, on 5 December 2026. Eurostat data can
be reused with the source named.

## Production in industry, monthly (`sts_inpr_m`)

`https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/sts_inpr_m`

- `unit=I21` (index, 2021 = 100), `s_adj=NSA` (unadjusted), from 2005-01, all countries.
- `nace_r2`: `C10` food, `C101` meat, `C102` fish, `C103` fruit and vegetables, `C104` oils and fats,
  `C105` dairy, `C1051` dairies, `C106` grain mill and starch, `C1061` grain mills, `C107` bakery,
  `C1071` bread, `C1072` rusks and biscuits, `C1073` pasta, `C108` other food, `C1081` sugar,
  `C1082` cocoa, chocolate and confectionery, `C1083` tea and coffee, `C109` animal feed, `C11` drinks.
- Kept: series with no missing month, at least 120 months, reaching September 2026 or later.
  161 came back with data, 144 are kept.

## EU trade since 1988 by HS2-4-6 and CN8 (Comext `DS-045409`)

`https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409`

- `reporter=FR`, `flow=1` (imports), `indicators=QUANTITY_IN_100KG`, `freq=M`, from 2010-01.
  Quantities are divided by 10 to give tonnes.
- 40 partner countries: BE NL DE IT ES IE PL PT AT DK SE LU GB CH TR UA CN IN ID MY PG TH CO GT HN BR
  AR MX NZ US CI GH EC CM GE AZ CL HU RO BG.
  The comparison products in the last row of the table were pulled with fewer partner countries.
- Kept: flows present in at least 90% of months since January 2015, up to August 2026. A month with no
  reported trade counts as zero. 191 flows are kept.
- For EU partners the country is where the goods were shipped from. For the others it is the country
  of origin. I am stating this from memory of Eurostat's method and did not re-read it today.

### All partners, with values (`imports_all_partners.csv`)

Same dataset, reporter and flow, downloaded by `fetch_imports.py` on 5 December 2026 at 13:21.

- `indicators=QUANTITY_IN_100KG` and `VALUE_IN_EUROS`, `freq=M`, from 2015-01, one request per HS6
  code, with no partner filter. Quantities are divided by 10 to give tonnes.
- Kept: partners with a two-letter code, months up to August 2026. This drops the aggregates
  (`WORLD`, `EXT_EU27_2020`, `INT_EU27_2020` and the like). September 2026 is dropped because its
  total across the 26 products is 34,467 tonnes against about 220,000 in the months before: trade
  with EU countries is not published for it yet.
- A few two-letter codes are not ISO countries (`QP`, `QV`, `QW`, `XC`, `XK`, `XS`). They are kept
  as Comext reports them and are small: `QW`, the largest, adds up to 1,895 tonnes over the period.
- Rows are as reported. A month with no declared trade has no row. Comext reports a quantity of
  exactly zero with a value in euros for 2,336 rows; these rows hold 0.0006% of the total value.

| HS6 | Product | Recipe ingredient |
|---|---|---|
| `110100` | wheat flour | wheat flour |
| `170199` | refined sugar (the code does not separate cane from beet) | cane sugar, sugar |
| `170114` | raw cane sugar | (not mapped) |
| `151190`, `151110` | palm oil, refined and crude | palm oil |
| `151329`, `151321` | palm kernel oil, refined and crude | palm kernel oil |
| `080222` | shelled hazelnuts | hazelnuts |
| `040210` | skimmed milk powder | skimmed milk powder |
| `040221` | milk powder, unsweetened | milk powder |
| `180500` | cocoa powder | fat-reduced cocoa |
| `170211`, `170219` | lactose | lactose |
| `230230` | wheat bran | wheat bran |
| `040900` | honey | honey |
| `283630` | sodium bicarbonate | raising agents |
| `110710` | malt | malted barley flour |
| `250100` | salt | salt |
| `110811` | wheat starch | wheat starch |
| `292320` | lecithins | soy lecithin |
| `291241` | vanillin | vanillin |
| `180100`, `180310`, `180400`, `180620`, `040510` | cocoa beans, paste and butter, industrial chocolate, butter | not in this recipe, kept for comparison |
