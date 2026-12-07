// Static narrative data for the landing page (/) and the walkthrough (/how-it-works).
// Every figure here is copied from reports/ (source given per block); nothing is computed in the browser.
// Langfuse links are the real traces of the 2026-12-05 runs.

const LF = "https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv";
export const lfTrace = (id: string) => `${LF}/traces/${id}`;

// ---------------------------------------------------------------- headline figures
/** reports/vibe_tuning_log.md (timeline: 11 runs, 246 experiments, clean audit on every run) and
 *  reports/variables.md ("Catalogue: 746 series (imp 277, prod 247, uv 207, fred 13, ext 2)"). */
export const TUNING = {
  runs: 11,
  experiments: 246,
  catalogue: 746,
  catalogueParts: [
    { key: "imp", label: "import volumes (t)", n: 277 },
    { key: "prod", label: "production indices", n: 247 },
    { key: "uv", label: "import unit values", n: 207 },
    { key: "fred", label: "commodity prices, FX", n: 13 },
    { key: "ext", label: "fetched by the H agent", n: 2 },
  ],
  auditClean: 11,
  /** Validation WAPE, first baseline -> current configuration (vibe_tuning_log.md, Summary). */
  demandVal: { from: 0.0793, to: 0.0579 },
  priceVal: { from: 0.2146, to: 0.2063 },
  folds: ["2024-09", "2025-03", "2025-09"],
  holdout: "2026-03 → 2026-08",
  horizonMonths: 6,
  importFlows: 71,
};

// ---------------------------------------------------------------- honest results
/**
 * Holdout 2026-03..2026-08, WAPE, Timestral-209M, history from 2015 (reports/backtests.csv, runs
 * bt-20261205T141909-fa700b for the agent variables and bt-20261205T144341-caa6f7 for the events).
 */
export interface ResultRow {
  target: "price" | "volume" | "demand";
  label: string;
  what: string;
  naive: number;
  history: number;
  agents: number;
  events: number | null;
  verdict: string;
  naiveWins: boolean;
}

export const RESULTS: ResultRow[] = [
  {
    target: "price",
    label: "Import prices",
    what: "unit values of 71 Comext import flows",
    naive: 0.3237,
    history: 0.2184,
    agents: 0.2162,
    events: 0.2159,
    verdict: "A third less error than last year's value. Vibe's catalogue variables add a little.",
    naiveWins: false,
  },
  {
    target: "volume",
    label: "Import volumes",
    what: "tonnes on the same 71 flows",
    naive: 0.4087,
    history: 0.271,
    agents: 0.271,
    events: 0.2683,
    verdict: "A third less error. No covariate helped; the verified events add 0.3 point.",
    naiveWins: false,
  },
  {
    target: "demand",
    label: "Biscuit demand",
    what: "synthetic company sales, monthly",
    naive: 0.0278,
    history: 0.0543,
    agents: 0.0635,
    events: null,
    verdict: "The seasonal naive wins. The synthetic series repeats its year almost exactly.",
    naiveWins: true,
  },
];

export const RESULTS_TRACE = lfTrace("b08ff669e64eac8874bb30ee6b88ede5");

// ---------------------------------------------------------------- pipeline and cast
export interface Stage {
  n: number;
  title: string;
  actor: string;
  line: string;
}

/** docs/diagrams.md, diagram 1. */
export const PIPELINE: Stage[] = [
  { n: 1, title: "Data in", actor: "Eurostat · Comext · company", line: "Public supply data and a synthetic company, in ClickHouse." },
  { n: 2, title: "Vibe tunes", actor: "Mistral Vibe · Large 4", line: "Chooses each forecast's covariates on validation folds." },
  { n: 3, title: "H agent browses", actor: "H Company web agent", line: "Finds dated events and extra series on the web." },
  { n: 4, title: "Timestral forecasts", actor: "Timestral-209M", line: "Demand, import volumes and prices, 6 months, P10–P90." },
  { n: 5, title: "BOM → needs", actor: "Recipe, in code", line: "Demand through the bill of materials into kg per ingredient." },
  { n: 6, title: "Planner proposes", actor: "Planner, in code", line: "Lead times, P90 safety stock, supplier reliability → orders." },
  { n: 7, title: "Large 4 explains", actor: "Mistral Large 4", line: "Writes why, from the plan's own numbers and sources." },
  { n: 8, title: "Human decides", actor: "Buyer · Control Tower", line: "Approve, modify or reject. Only approved orders reach the outbox." },
];

export interface CastMember {
  name: string;
  by: string;
  role: string;
  can: string;
  cannot: string;
  kind: "model" | "agent" | "code" | "human" | "trace";
}

export const CAST: CastMember[] = [
  {
    name: "Timestral",
    by: "Mistral · time-series model",
    role: "Forecasts demand, import volumes and prices 6 months ahead, with P10–P90 bands.",
    can: "Read history and the covariates it is given.",
    cannot: "Choose its own inputs.",
    kind: "model",
  },
  {
    name: "Vibe tuner",
    by: "Mistral Vibe · Mistral Large 4",
    role: "Runs experiments on 3 validation folds and freezes each target's variables.",
    can: "Call ./bp vars, search-vars, experiment, freeze.",
    cannot: "See the holdout, the raw data or the database.",
    kind: "agent",
  },
  {
    name: "Web agent",
    by: "H Company",
    role: "Browses for dated events (harvests, frosts, export bans) and fetches extra series.",
    can: "Propose signals with a source and a date.",
    cannot: "Get a signal used before it is verified.",
    kind: "agent",
  },
  {
    name: "Planner",
    by: "Deterministic code",
    role: "Turns forecasts into needs through the recipe, then into purchase proposals.",
    can: "Size orders on P90, lead times and supplier reliability.",
    cannot: "Place an order.",
    kind: "code",
  },
  {
    name: "Explainer",
    by: "Mistral Large 4",
    role: "Writes the reason for every proposal from the plan's own figures and sources.",
    can: "Explain and cite.",
    cannot: "Change a quantity.",
    kind: "model",
  },
  {
    name: "Buyer",
    by: "Human, in the Control Tower",
    role: "Approves, modifies or rejects. The decision is attached to the explanation's trace.",
    can: "Send an approved order to the outbox.",
    cannot: "Be skipped.",
    kind: "human",
  },
];

export const STACK = ["Mistral Large 4", "Mistral Vibe", "Timestral", "H Company", "ClickHouse", "Langfuse", "Eurostat · Comext", "Next.js"];

// ---------------------------------------------------------------- scene 1: data in
/** reports/variables.md catalogue, docs/data_sources.md. Shapes are drawn, not read: they illustrate the kinds of series. */
export const SOURCES = [
  { id: "comext", name: "Comext imports", unit: "t / month", detail: "71 import flows: ingredient × origin country", seed: 3 },
  { id: "uv", name: "Import unit values", unit: "€ / kg", detail: "price paid at the border, per flow", seed: 7 },
  { id: "prod", name: "Production indices", unit: "2021 = 100", detail: "Eurostat, by country and sector (C1072 biscuits…)", seed: 11 },
  { id: "company", name: "Company layer", unit: "synthetic", detail: "recipe (BOM), sales, stock, supplier terms", seed: 19 },
];

// ---------------------------------------------------------------- scene 2: the Vibe terminal
/**
 * Run 8, demand, 2026-12-05 13:18–13:21 UTC (reports/vibe_choices_langfuse.md, "demand: latest run"):
 * the commands Vibe ran and the scores they printed (mean validation WAPE, Δ vs the history-only baseline,
 * WAPE per fold). A selection of the 25 experiments, in order.
 */
export interface TermLine {
  vars: string;
  note: string;
  wape: number;
  delta: number;
  folds: string;
  exp: number;
}

export const VIBE_RUN = {
  target: "demand",
  trace: lfTrace("5a126ea1d9c909e7f4dbb300d6c4c064"),
  freezeTrace: lfTrace("d20b9d83f059840f1f55798f492f5bc7"),
  baseline: 0.0653,
  frozen: 0.0579,
  experiments: 25,
  candidates: 57,
  lines: [
    { exp: 1, vars: "", note: "baseline: history only, no covariates", wape: 0.0653, delta: 0, folds: "0.0581/0.0584/0.0794" },
    {
      exp: 2,
      vars: "weekdays,working_days_fr",
      note: "monthly output scales with number of working days",
      wape: 0.0618,
      delta: -0.0035,
      folds: "0.0544/0.0529/0.0782",
    },
    { exp: 3, vars: "fr_bakery_index", note: "French bakery production index leads demand", wape: 0.0661, delta: 0.0008, folds: "0.0597/0.0599/0.0786" },
    {
      exp: 5,
      vars: "imp_283630_pl,imp_170199_all",
      note: "imports of baking inputs are bought ahead of production",
      wape: 0.0668,
      delta: 0.0015,
      folds: "0.0604/0.0580/0.0819",
    },
    {
      exp: 6,
      vars: "weekdays,working_days_fr,fr_bakery_index,fr_food_index,de_biscuit_index",
      note: "calendar plus sector indices",
      wape: 0.0606,
      delta: -0.0047,
      folds: "0.0523/0.0541/0.0755",
    },
    {
      exp: 11,
      vars: "weekdays,working_days_fr,de_biscuit_index",
      note: "calendar plus German biscuit index is the core driver",
      wape: 0.061,
      delta: -0.0043,
      folds: "0.0534/0.0528/0.0768",
    },
    {
      exp: 17,
      vars: "weekdays,working_days_fr,de_biscuit_index,prod_es_c107",
      note: "prune: drop fr_bakery_index from best set",
      wape: 0.0599,
      delta: -0.0054,
      folds: "0.0525/0.0526/0.0747",
    },
    {
      exp: 21,
      vars: "weekdays,working_days_fr,de_biscuit_index,prod_it_c1072",
      note: "does the Italian biscuit index add anything?",
      wape: 0.0601,
      delta: -0.0052,
      folds: "0.0527/0.0539/0.0738",
    },
    {
      exp: 22,
      vars: "working_days_fr,de_biscuit_index",
      note: "prune: is weekdays needed on top of working_days_fr?",
      wape: 0.0579,
      delta: -0.0074,
      folds: "0.0486/0.0521/0.0730",
    },
  ] satisfies TermLine[],
  /** All 25 mean WAPEs in order, for the score strip. */
  all: [
    0.0653, 0.0618, 0.0661, 0.063, 0.0668, 0.0606, 0.0657, 0.0633, 0.063, 0.0612, 0.061, 0.0618, 0.0607, 0.06, 0.0608, 0.0609, 0.0599, 0.0608, 0.0619, 0.0608,
    0.0601, 0.0579, 0.061, 0.0587, 0.0627,
  ],
  freeze: "working_days_fr,de_biscuit_index",
  why: "together mean_wape 0.0579 vs 0.0653 history-only baseline (delta -0.0074), improving every fold",
};

// ---------------------------------------------------------------- scene 3: the H agent
/**
 * `bp discover --history`, 2026-12-05 (reports/vibe_tuning_log.md, "Dated events"): 7 events found, 5 verified,
 * 2 rejected because the source page was dated more than 45 days after `announced_on`.
 * The browsing lines are an abridged replay; the events, dates and verdicts are as recorded.
 */
export const H_RUN = {
  traces: [lfTrace("b926ef0335bc13e56f04321fd3f65fc7"), lfTrace("37235f9c46baf0c9b2de98a67460fbe3")],
  browse: [
    { url: "search: EU wheat harvest 2024 decline", read: "EU soft-wheat crop forecast cut, July 2024" },
    { url: "search: France honey production 2024", read: "French honey output plummets, September 2024" },
    { url: "search: palm oil supply 2025 outlook", read: "Supply constraints into 2025, December 2024" },
    { url: "search: cocoa price record February 2025", read: "Cocoa futures at record highs, February 2025" },
    { url: "search: Turkey hazelnut frost April 2025", read: "April frost damage in the Black Sea orchards" },
  ],
  events: [
    { id: "eu_wheat_production_decline_2024", material: "wheat flour", announced: "2024-07-13", effect: "2024-09 → 2025-02", verified: true },
    { id: "france_honey_production_plummet_2024", material: "honey", announced: "2024-09-09", effect: "2025-03 → 2025-08", verified: true },
    { id: "palm_oil_supply_constraints_2025", material: "palm oil", announced: "2024-12-20", effect: "2025-01 → 2026-02", verified: true },
    { id: "cocoa_price_record_surge", material: "fat-reduced cocoa", announced: "2025-02-06", effect: "2024-12 → 2026-02", verified: true },
    { id: "turkey_april_frost_hazelnut_crop_damage", material: "hazelnuts", announced: "2025-08-10", effect: "2025-04 → 2026-02", verified: true },
  ],
  rejected: 2,
  /** Live plan, decision 2026-11 (vibe_tuning_log.md, "Live plan"). */
  live: {
    title: "Georgian hazelnut crop damage",
    announced: "2026-10-29",
    factor: "×0.70",
    before: "25,960 kg",
    after: "18,170 kg",
  },
};

// ---------------------------------------------------------------- scene 5: recipe
/** lib/reference.ts RECIPE_KG_PER_TONNE (kg per tonne of finished biscuit), the largest lines. */
export const BOM = {
  product: "Chocolate-hazelnut biscuit",
  components: [
    {
      name: "Shell",
      kg: 600,
      lines: [
        { id: "wheat_flour", name: "Wheat flour", kg: 325 },
        { id: "palm_oil", name: "Palm oil", kg: 98 },
        { id: "cane_sugar", name: "Cane sugar", kg: 85 },
        { id: "palm_kernel_oil", name: "Palm kernel oil", kg: 25 },
      ],
      more: 12,
    },
    {
      name: "Filling",
      kg: 400,
      lines: [
        { id: "sugar", name: "Sugar", kg: 200 },
        { id: "palm_oil", name: "Palm oil", kg: 81.8 },
        { id: "hazelnuts", name: "Hazelnuts", kg: 52, risk: true },
        { id: "skimmed_milk_powder", name: "Skimmed milk powder", kg: 34.8 },
      ],
      more: 3,
    },
  ],
  ingredients: 19,
};

// ---------------------------------------------------------------- scenes 6–8: the hazelnut decision
/**
 * The live plan's hazelnut story (vibe_tuning_log.md, "Live plan"): the Georgian flow is cut to ×0.70 after the
 * H agent's verified event, the Georgian order drops from 25,960 kg to 18,170 kg and the rest of December's need
 * moves to the Netherlands and Türkiye. Lead times: lib/reference.ts COUNTRIES. Month-by-month stock levels
 * below are illustrative; the 25,960 → 18,170 kg figures are the backend's.
 */
export const HAZELNUT = {
  months: ["Nov", "Dec", "Jan", "Feb", "Mar", "Apr"],
  // illustrative cover path (tonnes) without and with the plan's orders
  stockNoAction: [34, 12, -9, -22, -34, -45],
  stockPlanned: [34, 30, 27, 29, 26, 28],
  safety: 18,
  suppliers: [
    { origin: "Georgia", lead: 40, note: "×0.70 · event", level: "watch" as const },
    { origin: "Türkiye", lead: 35, note: "usual origin", level: "ok" as const },
    { origin: "Netherlands", lead: 6, note: "short lead", level: "ok" as const },
  ],
  proposals: [
    { kind: "Event-adjusted", qty: "18,170 kg", from: "Georgia", when: "order Nov → Dec", note: "capped at reduced capacity (was 25,960 kg)" },
    { kind: "Replenish", qty: "rest of Dec", from: "Netherlands", when: "order Nov → Nov", note: "6-day lead time covers December" },
    { kind: "Replenish", qty: "rest of Dec", from: "Türkiye", when: "order Nov → Dec", note: "usual origin, P90 top-up" },
  ],
};

/** The explanation Mistral Large 4 writes for the Georgian proposal, built on the plan's figures above. */
export const EXPLANATION =
  "The H agent found a verified report of crop damage in Georgia, announced on 29 Oct 2026. In the event scenario the Georgian flow's availability drops to ×0.70, so the December order is capped at 18,170 kg instead of 25,960 kg. The rest of December's P90 need moves to the Netherlands (6-day lead time) and Türkiye. Without these orders, projected hazelnut stock falls below the P90 safety stock in December.";

/**
 * Traces that appear in the Langfuse panel as the story advances. Names as the backend writes them
 * (reports/vibe_choices_langfuse.md, backend/biscuitpilot: vibe-tuner:<target>, bp-experiment:<target>,
 * bp-freeze:<target>, h-agent-*, forecast:<target>, bp backtest <decision>, explain-<material>). The planner is
 * plain code and is not traced.
 */
export const TRACE_SPANS = [
  { scene: 2, name: "vibe-tuner:demand", detail: "Large 4 · 11 steps · audit clean", href: VIBE_RUN.trace },
  { scene: 2, name: "bp-experiment:demand", detail: "× 25 · one trace each" },
  { scene: 2, name: "bp-freeze:demand", detail: "working_days_fr, de_biscuit_index", href: VIBE_RUN.freezeTrace },
  { scene: 3, name: "h-agent-discover", detail: "2 runs · 7 events · 5 verified", href: H_RUN.traces[0] },
  { scene: 4, name: "forecast:price", detail: "Timestral-209M · P10/P50/P90" },
  { scene: 4, name: "bp backtest 2026-03-01", detail: "holdout scored once", href: RESULTS_TRACE },
  { scene: 7, name: "explain-hazelnuts", detail: "Large 4 · one generation per proposal" },
  { scene: 8, name: "decision: approved", detail: "attached to the explanation's trace" },
];
