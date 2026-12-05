// The five executive UI concepts shown under /concepts.

export interface ConceptMeta {
  slug: string;
  n: number;
  name: string;
  /** Where the user starts. */
  entry: string;
  thesis: string;
  /** Information architecture (top-level navigation). */
  arbo: string[];
  bestFor: string;
  tradeoff: string;
}

export const CONCEPTS: ConceptMeta[] = [
  {
    slug: "inbox",
    n: 1,
    name: "Decision Inbox",
    entry: "Decisions to take, ranked by money at stake",
    thesis: "Open on what needs a decision today. Each decision opens on its diagnosis, the market signals and indicators behind it, the supplier options and the action, on one screen.",
    arbo: ["Decide", "Market watch", "Suppliers", "Proof"],
    bestFor: "A purchasing director who wants to clear the day's decisions in minutes.",
    tradeoff: "Less room for exploration: the market is seen through the decisions it causes.",
  },
  {
    slug: "radar",
    n: 2,
    name: "Market Radar",
    entry: "What moved in the market, traced to our costs",
    thesis: "Lead with automated market watch. Every signal the agents catch is traced to an indicator, its proven effect on the forecast, the exposed materials and the action.",
    arbo: ["Radar", "Signals", "Indicator lab", "Impact"],
    bestFor: "Selling the market-watch value: the user sees the agents working for them.",
    tradeoff: "Decisions are one step further away.",
  },
  {
    slug: "scorecard",
    n: 3,
    name: "Supplier Scorecard",
    entry: "Who lets us down, why, and what it is worth",
    thesis: "Lead with supplier follow-up and benchmark. Suppliers are graded on facts (fill rate vs contract, delays, price vs market) and each weak one comes with a renegotiation brief.",
    arbo: ["League table", "Benchmark", "Renegotiations", "Watch"],
    bestFor: "Preparing supplier reviews and renegotiations with hard numbers.",
    tradeoff: "Demand and forecast quality are in the background.",
  },
  {
    slug: "tower",
    n: 4,
    name: "Control Tower",
    entry: "Every material × every risk, in one grid",
    thesis: "One heat grid: materials in rows, risk dimensions in columns (cover, price, suppliers, market signals, forecast confidence). Scan in five seconds, then open a material to see everything about it.",
    arbo: ["Grid", "Material file", "Decisions"],
    bestFor: "Fast diagnosis across 19 ingredients; the material is the unit of work.",
    tradeoff: "Dense; needs a minute of learning the grid.",
  },
  {
    slug: "brief",
    n: 5,
    name: "Morning Brief",
    entry: "A written one-page briefing",
    thesis: "A short written briefing: one headline, what changed, what to decide, supplier watch-list, and whether the AI is earning its keep. Every line unfolds in place for the detail.",
    arbo: ["Today's brief", "Past briefs", "Deep dives"],
    bestFor: "Executives on the move, and the weekly committee (printable, shareable).",
    tradeoff: "Linear reading; less suited to day-long operational work.",
  },
];
