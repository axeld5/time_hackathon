# Quick demo

One command, demo data, no backend and no API key.

```bash
cd frontend
npm run demo            # rebuild (~30 s), then serve on http://localhost:3077
npm run demo -- --fast  # restart in ~3 s, reusing the last demo build
```

The script frees the port if it is busy, rebuilds with demo data (`NEXT_PUBLIC_USE_MOCKS=1`), starts the server and checks
that every page answers 200 (`/`, `/how-it-works`, `/control-tower`, `/overview`, `/procurement`,
`/procurement/hazelnuts`, `/suppliers`, `/backtest`, `/experiments`). `Ctrl+C` stops the server. Another port:
`npm run demo -- --port 4000`.

To record the 3-minute video, follow [`docs/DEMO_VIDEO.md`](../docs/DEMO_VIDEO.md).

## If something goes wrong during the demo

| Symptom | What to do |
|---|---|
| Blank page, "This page could not be found", `ChunkLoadError` | Old server or old build: `npm run demo` (without `--fast`), then reload with Ctrl+Shift+R. |
| `EADDRINUSE`, port 3077 busy | `npm run demo` frees the port itself. Otherwise: `npm run demo -- --port 4000`. |
| The figures are not the demo ones, or network errors | A `.env.local` points to an API: `npm run demo` forces the demo data whatever `.env.local` says. |
| Not sure the server is running | In another terminal: `npm run demo -- --check`. |
| Approved decisions disappeared | Expected: they live in memory, and a reload resets the queue (handy to replay the demo). |
| No map background on `/suppliers` | OpenStreetMap tiles need the internet; the rest of the app works offline. |

Before going on stage: `npm run demo`, open the tab, and leave it running. Fallback: `npm run demo -- --fast`.

## The tour (3 minutes)

1. **Landing** (`/`): "Forecast, then prescribe." The logo's three bars swing into a forecast fan; the figures count up
   (246 experiments, 746 series, −33 % price error vs naive). Scroll: the 8-step pipeline, the cast, the honest results
   (naive wins on demand).
2. **Walkthrough** (`/how-it-works?autoplay=1`): eight scenes on a timeline, from data in to the signed order, with the
   Langfuse traces piling up on the right. ←/→ to step, space to pause.
3. **Control Tower grid** (`/control-tower`): "3 of 19 ingredients need a decision". One row per ingredient, one column per
   question; Act (red-orange) means decide, Watch (amber) means keep an eye on it. Columns marked ◇ are illustrative concept
   data.
4. **Hazelnuts** (click the row): the same strip of cells as in the grid, the proposals, stock vs need.
5. **Explanation** on a proposal: Mistral Large 4's reason and its Langfuse trace. **Approve**: the Decisions count drops by
   one; **Order** writes it to the outbox (nothing is sent).
6. **Experiments** (`/experiments`): the frozen variables per target, the 25 real experiments of the last demand run, each
   with its trace.
7. **Backtest** (`/backtest`): the holdout Mar → Aug 2026. Prices and volumes: a third less error than the seasonal naive.
   Demand: the naive wins.

Suppliers are fictional companies; their behaviour comes from the real Eurostat import flows of their country. The Control
Tower's signals, indicators, supplier scores and renegotiation figures are illustrative concept data (`lib/intel`).
