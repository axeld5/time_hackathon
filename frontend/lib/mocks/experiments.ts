// Mock tuning history (Mistral Vibe) and variable registry per forecast target. Illustrative only.

import type { Experiment, ExperimentTarget, VariableInfo } from "../types";

export const LANGFUSE_DEMO = "https://cloud.langfuse.com/project/biscuitpilot-demo/traces";
export const trace = (id: string) => `${LANGFUSE_DEMO}/${id}`;

const FOLDS = "cv 2024-03-04 · 2024-09-02 · 2025-03-03";

function runs(target: string, rows: [string, string[], number, string][]): Experiment[] {
  return rows.map(([ts, vars, wape, note], i) => ({
    run_id: `${target}-r${String(i + 1).padStart(2, "0")}`,
    ts,
    fold: FOLDS,
    vars,
    wape,
    note,
    langfuse_url: trace(`vibe-${target}-r${String(i + 1).padStart(2, "0")}`),
  }));
}

const v = (name: string, description: string, status: VariableInfo["status"], delta_wape: number | null, note: string): VariableInfo => ({
  name,
  description,
  status,
  delta_wape,
  note,
});

const DEMAND_KEPT = ["christmas_season", "easter", "gms_promo", "list_price", "summer_tourism"];

export function buildExperiments(): ExperimentTarget[] {
  return [
    {
      target: "demand",
      frozen: {
        vars: DEMAND_KEPT,
        rationale:
          "Configuration gelée après 9 essais sur les 3 plis de validation : Noël, Pâques, promotions GMS, prix catalogue et saison touristique réduisent la WAPE de 18,1 % à 12,4 %. Les variables météo (vent, température) et les mentions sociales dégradent la prévision hors échantillon : elles sont écartées. Le holdout (décision 2025-09-01) n'a jamais été consulté pendant le tuning.",
        frozen_at: "2026-11-24T16:40:00Z",
        langfuse_url: trace("vibe-demand-freeze"),
      },
      experiments: runs("demand", [
        ["2026-11-20T09:12:00Z", [], 0.181, "Référence : Timestral sur l'historique seul."],
        ["2026-11-20T09:31:00Z", ["christmas_season"], 0.148, "Noël explique l'essentiel du pic de décembre (−3,3 pt)."],
        ["2026-11-20T10:02:00Z", ["christmas_season", "gms_promo"], 0.136, "Les promotions GMS planifiées captent les pics de février et d'avril."],
        ["2026-11-20T10:40:00Z", ["christmas_season", "gms_promo", "list_price"], 0.131, "Prix catalogue : effet modeste mais stable sur les 3 plis."],
        ["2026-11-21T08:15:00Z", DEMAND_KEPT, 0.124, "Pâques + saison touristique : meilleure prévision des boutiques du littoral."],
        ["2026-11-21T09:02:00Z", [...DEMAND_KEPT, "wind_quimper"], 0.13, "Vent : +0,6 pt, corrélation fortuite sur un seul pli → écarté."],
        ["2026-11-21T09:44:00Z", [...DEMAND_KEPT, "social_mentions"], 0.128, "Mentions sociales : signal bruité, non connu sur l'horizon → écarté."],
        ["2026-11-24T14:20:00Z", [...DEMAND_KEPT, "temperature_quimper"], 0.127, "Température : aucun gain hors été → écartée."],
        ["2026-11-24T16:35:00Z", [...DEMAND_KEPT, "festival_cornouaille"], 0.119, "Signal découvert par l'agent H : −0,5 pt (boutiques, fin juillet). Testé hors configuration gelée."],
      ]),
      variables: [
        v("christmas_season", "Semaines de Noël (rampe déc.)", "kept", -0.033, "Plus fort gain, tous canaux."),
        v("gms_promo", "Promotions GMS planifiées", "kept", -0.012, "Connue sur l'horizon (calendrier enseignes)."),
        v("list_price", "Prix de vente catalogue €/kg", "kept", -0.005, "Effet prix stable."),
        v("summer_tourism", "Saison touristique bretonne", "kept", -0.004, "Boutiques propres du littoral."),
        v("easter", "Semaine de Pâques ±1", "kept", -0.003, "Pic de Pâques (28 mars 2027)."),
        v("wind_quimper", "Vent Quimper (réel)", "dropped", 0.006, "Dégrade la WAPE hors échantillon."),
        v("social_mentions", "Mentions réseaux sociaux", "dropped", 0.004, "Bruité, non connu sur l'horizon."),
        v("temperature_quimper", "Température moyenne Quimper (réelle)", "dropped", 0.003, "Aucun gain significatif."),
        v("school_holidays_b", "Vacances scolaires zone B", "never_tried", null, "Redondante avec la saison touristique ?"),
        v("rain_quimper", "Pluie Quimper (réelle)", "never_tried", null, ""),
        v("festival_cornouaille", "Festival de Cornouaille (Quimper, fin juillet) — dates annoncées", "discovered", -0.005, "Découvert par l'agent H, connu sur l'horizon."),
      ],
    },
    {
      target: "price",
      frozen: {
        vars: ["cocoa_index", "sugar_index", "wheat_index"],
        rationale:
          "Les indices matières premières réels (FRED : cacao, sucre, blé) expliquent la dérive des prix fournisseurs. Le signal « gel des noisetiers turcs 2025 » découvert par l'agent H améliore fortement les noisettes : il est proposé pour la prochaine configuration.",
        frozen_at: "2026-11-25T10:05:00Z",
        langfuse_url: trace("vibe-price-freeze"),
      },
      experiments: runs("price", [
        ["2026-11-22T08:00:00Z", [], 0.112, "Référence : historique de prix seul."],
        ["2026-11-22T08:41:00Z", ["cocoa_index"], 0.084, "Indice cacao : −2,8 pt (chocolat surtout)."],
        ["2026-11-22T09:20:00Z", ["cocoa_index", "sugar_index"], 0.078, "Indice sucre : −0,6 pt."],
        ["2026-11-22T10:02:00Z", ["cocoa_index", "sugar_index", "wheat_index"], 0.074, "Indice blé : −0,4 pt (farine)."],
        ["2026-11-25T09:50:00Z", ["cocoa_index", "sugar_index", "wheat_index", "gel_noisette_turquie_2025"], 0.051, "Gel 2025 (agent H) : −2,3 pt, noisettes turques."],
      ]),
      variables: [
        v("cocoa_index", "FRED PCOCOUSDM (réel)", "kept", -0.028, "Chocolat."),
        v("sugar_index", "FRED PSUGAISAUSDM (réel)", "kept", -0.006, "Sucre."),
        v("wheat_index", "FRED PWHEAMTUSDM (réel)", "kept", -0.004, "Farine."),
        v("gel_noisette_turquie_2025", "Gel tardif d'avril 2025 sur les noisetiers de la mer Noire (Giresun, Ordu)", "discovered", -0.023, "Découvert par l'agent H."),
      ],
    },
    {
      target: "delay",
      frozen: {
        vars: ["winter"],
        rationale: "L'hiver allonge les délais des fournisseurs éloignés. Les préavis de grève portuaire (agent H) expliquent les retards turcs de janvier : à intégrer.",
        frozen_at: "2026-11-25T11:30:00Z",
        langfuse_url: trace("vibe-delay-freeze"),
      },
      experiments: runs("delay", [
        ["2026-11-23T08:00:00Z", [], 0.38, "Référence : historique des retards."],
        ["2026-11-23T08:52:00Z", ["winter"], 0.307, "Hiver : −7,3 pt."],
        ["2026-11-25T11:10:00Z", ["winter", "greve_ports"], 0.265, "Grèves portuaires (agent H) : −4,2 pt sur Fındık Karadeniz."],
      ]),
      variables: [
        v("winter", "Hiver (déc.–fév.)", "kept", -0.073, ""),
        v("greve_ports", "Préavis de grève portuaire (Marseille-Fos, Le Havre)", "discovered", -0.042, "Découvert par l'agent H."),
      ],
    },
    {
      target: "volume",
      frozen: {
        vars: ["winter", "cocoa_index"],
        rationale: "Le taux de service baisse en hiver et quand le cacao est sous tension. Le gel 2025 explique la chute à ~45 % du fournisseur turc.",
        frozen_at: "2026-11-25T14:00:00Z",
        langfuse_url: trace("vibe-volume-freeze"),
      },
      experiments: runs("volume", [
        ["2026-11-23T13:00:00Z", [], 0.086, "Référence : historique des taux de service."],
        ["2026-11-23T13:40:00Z", ["winter"], 0.077, "Hiver : −0,9 pt."],
        ["2026-11-23T14:22:00Z", ["winter", "cocoa_index"], 0.066, "Tension cacao : −1,1 pt (chocolatiers)."],
        ["2026-11-25T13:45:00Z", ["winter", "cocoa_index", "gel_noisette_turquie_2025"], 0.048, "Gel 2025 : −1,8 pt (noisettes)."],
      ]),
      variables: [
        v("winter", "Hiver (déc.–fév.)", "kept", -0.009, ""),
        v("cocoa_index", "FRED PCOCOUSDM (réel)", "kept", -0.011, ""),
        v("gel_noisette_turquie_2025", "Gel tardif d'avril 2025 sur les noisetiers de la mer Noire", "discovered", -0.018, "Découvert par l'agent H."),
      ],
    },
  ];
}
