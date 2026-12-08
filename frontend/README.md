# BiscuitPilot — frontend

English UI for BiscuitPilot: forecast demand, then prescribe raw-material purchases for a biscuit maker.
Next.js (App Router, TypeScript, Tailwind v4), **recharts** charts, **react-leaflet** map with OpenStreetMap tiles.

> Supply and national production data: Eurostat (public). Company sales, stocks and supplier terms are synthetic.
> Use case inspired by the Biscuiterie de Quimper.

The time step is **monthly**: every period is the first day of its month (`YYYY-MM-01`), shown as "Dec 2026".
The live decision looks 6 months ahead; biscuit demand is in tonnes (t), ingredient quantities in kg, lead times in days,
stock cover in months.

## Pages

| Route | Content |
|---|---|
| `/` | Landing page: hero (the logo's bars turn into a forecast fan), the 8-step pipeline, the cast of agents, honest holdout results from `reports/backtests.csv`, calls to action. Static narrative, no API call |
| `/how-it-works` | 8-scene walkthrough built for recording: ←/→ and space, `?autoplay=1` timeline mode, `?scene=n`, `?speed=0.75`, `?at=ms` (freeze a frame). Static narrative from `lib/story/data.ts` (figures from `reports/`) |
| `/control-tower` | Control Tower: ingredients × risk heat grid, material file (decide, stock vs need, supplier benchmark, market watch, agent indicators), decision queue, supplier / signal / indicator drawers. Intelligence layer mocked in `lib/intel` |
| `/overview` | Overview: KPIs, total demand P10–P90 vs last year, demand per channel, material risks |
| `/procurement` | Recipe ingredients table (need, stock, on order, months of cover, risk) + purchase proposals |
| `/procurement/[materialId]` | Need vs projected stock vs deliveries per month, forecasts per import origin (price, delay, fill rate), proposals (Approve / Modify / Reject, then Execute → outbox) |
| `/suppliers` | Map of import origins (Europe / World framing) coloured by risk + table (price trend, delay P50, fill rate P50) |
| `/backtest` | WAPE / WQL / MASE / bias / coverage of the 4 methods on a past 6-month holdout + actual vs methods chart |
| `/experiments` | Per target: frozen configuration, Vibe runs, variables kept / dropped / never tried / discovered, "Add back", "Run a discovery (H agent)" |

Every page is a client component reading the API through `lib/api.ts` (SWR); the UI assumes nothing beyond the JSON shapes
of the HTTP contract (`CONTRACTS.md`, "API HTTP" section). `lib/types.ts` mirrors the monthly contract: `period`,
`decision_period`, `horizon_months`, `order_period`, `delivery_period`, `cover_months`, `nominal_lead_days`,
`demand_next_horizon_t`, and a `country` (ISO2) on suppliers. The per-month flows of `GET /api/materials/{id}` keep the
contract key `weekly`; `monthly` is accepted as an alias.

Suppliers are import flows: `supplier_id = "<material>__<ISO2>"` (e.g. `hazelnuts__TR`, "Hazelnuts — Turkey (import flow)"),
located at the country centroid. The map groups flows sharing an origin into one dot.

## Environment variables

| Variable | Role |
|---|---|
| `API_ORIGIN` | Origin of the FastAPI backend, e.g. `http://localhost:8000`, read on the server only (preferred). The browser calls the UI's own `/api/...`, and the route handler `app/api/[...path]/route.ts` forwards each call to `API_ORIGIN/api/...`: no CORS, and the API URL never reaches the browser. |
| `NEXT_PUBLIC_API_URL` | Fallback when `API_ORIGIN` is not set: the browser calls this origin directly (the client appends `/api/...`), so the API must allow the UI origin (CORS, `BP_CORS_ORIGINS`). |
| `NEXT_PUBLIC_USE_MOCKS` | `1` forces the mocks even if an API is set. |

`API_ORIGIN` is read twice. At build time, its presence switches the bundle to the proxy (`next.config.ts` inlines
`NEXT_PUBLIC_API_PROXY=1`). At run time, the proxy reads its value, so the same build can point at another API by
changing the variable and restarting. Set at build but missing at run time, the proxy answers 503.

Without `API_ORIGIN` and `NEXT_PUBLIC_API_URL` (or with `NEXT_PUBLIC_USE_MOCKS=1`), the app serves the **mocks** in `lib/mocks/` (same shapes
as the contract) and shows the "demo data (mock)" badge. Mutations (approve, modify, reject, execute, add a variable back,
H agent discovery) change an in-memory state in the browser: it survives navigation and resets on page reload. Mock figures
are illustrative. They follow the recipe (19 ingredients, shell 600 kg + filling 400 kg per tonne), the main import origins
per ingredient, a live decision in Dec 2026 and a backtest holdout from Mar to Aug 2026. Backtest scores, frozen
variables, Vibe experiments and their Langfuse links are the real ones from `reports/` (`lib/mocks/reports.ts`,
`lib/mocks/backtest.ts`); the monthly series behind them are illustrative. The story: Turkish hazelnut
flows collapsed in 2025–26 while Italy grew (high risk); fat-reduced cocoa is under price pressure (medium risk).

`NEXT_PUBLIC_*` variables (and whether `API_ORIGIN` is set) are baked in at build time: rebuild after changing them.

## Run

```bash
cd frontend
npm install
npm run dev                                          # mocks, http://localhost:3000
API_ORIGIN=http://localhost:8000 npm run dev          # against the real API, through the /api proxy
npm run build && npm start                           # local production build
npm run lint
```

With `API_ORIGIN`, the browser only talks to the UI. With `NEXT_PUBLIC_API_URL` instead, the API must allow the
frontend origin (CORS) since calls are made from the browser.

## Vercel

- Root directory: `frontend`, framework Next.js (auto-detected), command `npm run build`.
- Set `API_ORIGIN` (public HTTPS origin of the API, e.g. `https://biscuitpilot-api-production.up.railway.app`) in the
  project variables, then redeploy: the browser calls the deployment's `/api`, proxied by a Vercel function. Put the
  functions in a region near the API (Project Settings, Functions). Without `API_ORIGIN` or `NEXT_PUBLIC_API_URL`, the
  deployment runs on mocks.
- OpenStreetMap tiles need no key (attribution shown on the map); for heavy traffic, use a dedicated tile provider.

## Structure

```
app/                    routes (thin pages that mount the views)
components/views/       one view per page
components/charts/      recharts charts (colour-blind-safe palette, legends + data table)
components/             shared UI (cards, badges, ProposalCard, SupplierMap…)
lib/types.ts            types mirroring the JSON contract + ApiClient interface
lib/api.ts              typed HTTP client / mock switch
lib/hooks.ts            SWR hooks + job polling
lib/mocks/              in-memory implementation of the contract
lib/reference.ts        English labels, recipe / BOM tree, import origins used by the mocks
lib/format.ts           en-GB formatting (numbers, €, kg, t, periods)
```

## Demo

`npm run demo` frees port 3077, rebuilds with demo data and serves `/control-tower`; `npm run demo -- --fast` relaunches in seconds.
Runbook, troubleshooting and the 3-minute walkthrough: [`DEMO.md`](DEMO.md).
