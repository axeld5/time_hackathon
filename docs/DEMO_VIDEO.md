# BiscuitPilot: the 3:00 video

A shot list for one continuous screen recording: landing → walkthrough on autoplay → one Control Tower decision →
Experiments and Backtest → close. Timestamps are the cut; the voice-over can be recorded live or laid over afterwards
(about 2.5 words a second fits the lines below).

## Recording settings

| Setting | Value |
|---|---|
| Build | The demo build: `cd frontend && npm run demo` (serves http://localhost:3077 with demo data), or the Vercel preview of the branch. Not `npm run dev`: the dev build shows the Next.js indicator in a corner. |
| Window | Exactly **1440 × 900** CSS pixels, browser zoom 100 %. In Chrome: DevTools → device toolbar → Responsive 1440 × 900, then close DevTools, or size the window with a window manager. Hide the bookmarks bar. |
| Theme | **Dark.** Click the moon button in the top bar once; the choice is remembered. |
| Motion | System setting "Reduce motion" **off** (with it on, every animation shows its final frame). |
| Pointer | In `/how-it-works?autoplay=1` the controls and the pointer hide after 2 s without moving the mouse. Do not touch the mouse during the walkthrough. |
| State | Reload `/control-tower` right before recording: decisions live in memory, a reload resets the queue to 5 open proposals. |
| Map | `/suppliers` needs the internet for map tiles. It is not in this cut; skip it when offline. |
| Audio | Record the voice-over separately if possible; the scene timings below leave room for each line. |

Pre-flight: open every URL below once (warms the pages), set the dark theme, then go back to `/` and reload.

## Shot list

The walkthrough runs at `speed=1.2`, so its eight scenes take 1:40 instead of 2:00.

| Time | Screen (URL) | Action | Voice-over |
|---|---|---|---|
| 0:00–0:06 | `/` (landing, top) | Reload. Let the hero play: the logo's three bars stand up and swing into a forecast fan; the Act marker appears where P90 need rises above the stock cover. | "This is BiscuitPilot. It forecasts what a biscuit maker will need, then prescribes what to buy." |
| 0:06–0:11 | `/` | Do nothing: the four figures count up. | "Two hundred and forty-six experiments by a Mistral agent, seven hundred and forty-six public series, a third less price error than last year's value." |
| 0:11–0:15 | `/#pipeline` | Scroll slowly to the pipeline strip; the packet runs along the eight steps. | "Eight steps, from a public statistic to a signed purchase order." |
| 0:15–0:18 | `/#results` → bottom | Keep scrolling through Honest results to the closing block. Click **Play the 2-minute walkthrough**. | "And we show where it doesn't win." |
| 0:18–0:30 | `/how-it-works?autoplay=1&speed=1.2` scene 1, Data in | Hands off the mouse. The series draw themselves; the catalogue counts to 746. | "Eurostat and Comext import data, plus a synthetic company, land in ClickHouse: seven hundred and forty-six series the agents can search." |
| 0:30–0:44 | scene 2, Vibe tunes | The terminal replays the real `./bp experiment` calls of the last demand run; the best score steps down, then `./bp freeze`. | "Mistral Vibe, on Large 4, runs experiments on three validation folds and freezes only what helps. It cannot see the holdout, the raw data or the database." |
| 0:44–0:57 | scene 3, The H agent browses | The browser types its searches; five verified events land on the timeline; the live Georgian event appears under Watch. | "H Company's web agent finds dated events: frosts, harvests, export bans. Only verified events, announced before the decision, are used." |
| 0:57–1:10 | scene 4, Timestral forecasts | History draws in, the P10–P90 fan opens, then the holdout bars. | "Timestral forecasts demand, import volumes and prices six months ahead, as a fan. On prices it cuts the error by a third." |
| 1:10–1:20 | scene 5, Recipe → needs | Shell and filling split into kilograms per ingredient. | "The recipe turns tonnes of biscuit into kilograms of each ingredient, at the median and at P90." |
| 1:20–1:33 | scene 6, The planner proposes | Stock without action falls below the safety stock (Act); lead times; three proposals slide in. | "Plain code weighs lead times, safety stock and supplier reliability. The Georgian order is capped at eighteen tonnes; the rest moves to the Netherlands and Türkiye." |
| 1:33–1:46 | scene 7, Large 4 explains | The explanation types itself; the facts it cites light up. | "Mistral Large 4 explains each proposal from the plan's own numbers. It can explain; it cannot change a quantity." |
| 1:46–1:58 | scene 8, A human decides | Approve is pressed, the order lands in the outbox, the trace chain builds, then the end card. | "A buyer approves, modifies or rejects. Only approved orders reach the outbox, and every step is traced in Langfuse." |
| 1:58–2:04 | `/control-tower` | Click **Open the Control Tower** on the end card. The heat grid reveals in a stagger. | "This is the buyer's screen: every ingredient, every risk." |
| 2:04–2:10 | `/control-tower`, Grid | Point at the headline "3 of 19 ingredients need a decision", then click the **Hazelnuts** row. | "Three ingredients need a decision. Red-orange means act, amber means watch." |
| 2:10–2:18 | Hazelnuts file | Click **Explanation** on the first proposal. | "Here is why the plan wants to buy, written by Large 4, with its trace." |
| 2:18–2:24 | Hazelnuts file | Click **Approve**. The status turns to approved and the Decisions count drops by one. | "Approved." |
| 2:24–2:30 | Hazelnuts file | Click **Order**: the purchase order id appears with "outbox". | "The order goes to the outbox. Nothing is sent without a human." |
| 2:30–2:40 | `/experiments` | Click **Experiments** in the top bar. Hover the frozen variables, then the run chart. | "Every one of the agent's experiments is here, with its score and its Langfuse trace." |
| 2:40–2:50 | `/backtest` | Click **Backtest**, then the **Prices** tab, then **Demand**. | "On a holdout the agents never saw: a third less error on import prices and volumes. On demand, last year's value wins, and we say so." |
| 2:50–3:00 | `/` | Click the BiscuitPilot logo. Rest on the hero. | "BiscuitPilot. Forecast, then prescribe." |

## Backup takes

- Any walkthrough scene on its own: `/how-it-works?scene=4` (← / → to step, space to pause), or freeze a frame for a still with
  `/how-it-works?scene=4&at=14000`.
- Slower walkthrough for a live talk: `/how-it-works?autoplay=1&speed=0.75` (about 20 s a scene, 2:40 in all).
- If the Control Tower queue is already decided: reload the page.

## Figures said on screen, and their source

| Figure | Source |
|---|---|
| 11 Vibe runs, 246 experiments, clean tool audit on every run | `reports/vibe_tuning_log.md`, `reports/vibe_choices_langfuse.md` |
| 746 series in the catalogue | `reports/variables.md` ("Catalogue: 746 series") |
| Price WAPE 32.4 % → 21.6 %, volume 40.9 % → 26.8 %, demand naive 2.8 % vs 5.4 % (history only) / 6.3 % (with Vibe variables) | `reports/backtests.csv`, holdout 2026-03..08 |
| Demand validation 0.0653 → 0.0579 in the last run | `reports/vibe_choices_langfuse.md`, "demand: latest run" |
| Georgian order 25,960 kg → 18,170 kg | `reports/vibe_tuning_log.md`, "Live plan" |

The stock levels in scene 6 and the series shapes in scenes 1 and 4 are illustrative; they say so on screen.
