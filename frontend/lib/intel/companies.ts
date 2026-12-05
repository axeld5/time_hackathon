// Fictional supplier companies, one per import flow (material × origin country). Their behaviour
// (prices, delays, fill rates) follows the real Eurostat import flow of their country; the company
// itself — name, city, contract — is synthetic, like the rest of the company data. Some companies
// supply several ingredients, as a real mill or dairy would. Any resemblance to a real firm is
// unintended.

import { countryName } from "../reference";

export interface SupplierCompany {
  company: string;
  /** Short name for dense views (grid cells, chart labels). */
  short: string;
  city: string;
}

const c = (company: string, short: string, city: string): SupplierCompany => ({ company, short, city });

const BREITENAU = c("Breitenau Mühlenwerke GmbH", "Breitenau", "Magdeburg");
const VAL_DE_DYLE = c("Meunerie Val-de-Dyle SA", "Val-de-Dyle", "Wavre");
const ALLGAEUER = c("Allgäuer Molkenwerk GmbH", "Allgäuer Molkenwerk", "Kempten");
const NORDHAFEN = c("Nordhafen Zuckerhandel GmbH", "Nordhafen", "Hamburg");

export const SUPPLIER_COMPANIES: Record<string, SupplierCompany> = {
  wheat_flour__DE: BREITENAU,
  wheat_flour__BE: VAL_DE_DYLE,
  wheat_bran__DE: BREITENAU,
  wheat_bran__BE: VAL_DE_DYLE,
  cane_sugar__DE: NORDHAFEN,
  cane_sugar__NL: c("Suikerkade Trading B.V.", "Suikerkade", "Rotterdam"),
  sugar__DE: c("Börde Rübenzucker GmbH", "Börde Rübenzucker", "Wanzleben"),
  sugar__BE: c("Sucrerie Mehaigne SA", "Sucrerie Mehaigne", "Huy"),
  palm_oil__NL: c("Oliehaven Refining B.V.", "Oliehaven", "Zaandam"),
  palm_oil__ES: c("Aceites Bahía Sur S.L.", "Bahía Sur", "Algeciras"),
  palm_kernel_oil__NL: c("Kernolie Partners B.V.", "Kernolie", "Rotterdam"),
  palm_kernel_oil__BE: c("Scheldt Oleo NV", "Scheldt Oleo", "Antwerp"),
  lactose__DE: ALLGAEUER,
  lactose__DK: c("Jyske Mælkeprodukter A/S", "Jyske Mælk", "Herning"),
  milk_powder__DE: ALLGAEUER,
  milk_powder__BE: c("Laiterie des Hautes Fagnes SA", "Hautes Fagnes", "Malmedy"),
  skimmed_milk_powder__DE: ALLGAEUER,
  skimmed_milk_powder__GB: c("Pennine Dairy Ingredients Ltd", "Pennine Dairy", "Carlisle"),
  honey__ES: c("Mieles Sierra Alta S.L.", "Sierra Alta", "Teruel"),
  honey__UA: c("Poltava Bee Products LLC", "Poltava Bee", "Poltava"),
  raising_agents__ES: c("Química Levante S.A.", "Química Levante", "Valencia"),
  raising_agents__DE: c("Backtriebmittel Rhein GmbH", "Backtrieb Rhein", "Ludwigshafen"),
  malted_barley_flour__BE: c("Malterie Haute-Meuse SA", "Haute-Meuse", "Namur"),
  malted_barley_flour__DE: c("Bamberger Malzmühle GmbH", "Bamberger Malz", "Bamberg"),
  fat_reduced_cocoa__NL: c("Zaanstad Cacao B.V.", "Zaanstad Cacao", "Zaandam"),
  fat_reduced_cocoa__DE: c("Elbe Kakaowerke GmbH", "Elbe Kakao", "Hamburg"),
  fat_reduced_cocoa__BE: c("Cacaoterie Flandria NV", "Flandria", "Ghent"),
  salt__ES: c("Salinas del Cabo S.A.", "Salinas del Cabo", "Alicante"),
  salt__DE: c("Solewerk Südharz GmbH", "Solewerk Südharz", "Nordhausen"),
  wheat_starch__BE: c("Amidonnerie de l'Escaut SA", "Amidonnerie Escaut", "Tournai"),
  wheat_starch__NL: c("Zetmeel Noord B.V.", "Zetmeel Noord", "Groningen"),
  soy_lecithin__NL: c("Lecithine Europoort B.V.", "Lecithine Europoort", "Rotterdam"),
  soy_lecithin__IT: c("Emulsioni Padane S.r.l.", "Emulsioni Padane", "Cremona"),
  vanillin__US: c("Great Lakes Aroma Corp.", "Great Lakes Aroma", "Cleveland"),
  vanillin__DE: c("Weser Aromastoffe GmbH", "Weser Aroma", "Hameln"),
  hazelnuts__TR: c("Karadeniz Fındık İhracat A.Ş.", "Karadeniz Fındık", "Ordu"),
  hazelnuts__IT: c("Nocciolificio Tre Colline S.r.l.", "Tre Colline", "Cortemilia"),
  hazelnuts__GE: c("Kolkheti Nuts LLC", "Kolkheti Nuts", "Zugdidi"),
};

export function companyOf(supplierId: string): SupplierCompany {
  const known = SUPPLIER_COMPANIES[supplierId];
  if (known) return known;
  const iso = supplierId.split("__")[1] ?? "";
  return { company: supplierId, short: supplierId, city: countryName(iso) };
}

/** "Ordu, Turkey" */
export function placeOf(supplierId: string): string {
  const iso = supplierId.split("__")[1] ?? "";
  return `${companyOf(supplierId).city}, ${countryName(iso)}`;
}
