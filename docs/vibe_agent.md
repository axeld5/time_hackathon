# The Vibe tuning agent: approach, effort, what to improve, and the tuning loop

BiscuitPilot lets an LLM agent decide **which covariates Timestral reads** for each forecast target. This page
explains how that agent works, how variables were tried on 2026-12-05, how much time and tokens it took, and
what we would change. Figures come from the Langfuse traces (`backend/scripts/langfuse_summary.py`) and the
`tuning_runs` table; the run-by-run detail is in [`reports/vibe_choices_langfuse.md`](../reports/vibe_choices_langfuse.md)
and the performance evolution in [`reports/vibe_tuning_log.md`](../reports/vibe_tuning_log.md).

## 1. The approach

**Agent.** Mistral Vibe (CLI agent) driven by Mistral Large 4, started headless by `bp tune --target T`
(`backend/biscuitpilot/tuner/run.py`). It works in `backend/agent_workspace/`, where a wrapper script only
allows a few `./bp` commands:

| Tool | What it does |
|---|---|
| `bp vars` | list the candidate variables of the target |
| `bp search-vars` | browse the pre-screened catalogue (744 public series: Eurostat production indices for every country, Comext imports and unit values by product and origin, FRED prices), by rank, material or keyword |
| `bp experiment --vars a,b --note "hypothesis"` | forecast the 3 validation folds with Timestral-28M and print WAPE / WQL / MASE per fold, the mean, and the delta vs history only |
| `bp history` | previous experiments of this target |
| `bp discover` / `bp fetch-series` | ask the H Company web agent for dated events or for an extra public data series |
| `bp freeze --vars ... --why "..."` | freeze the chosen set with a rationale listing kept and dropped variables |

**Protocol given in the prompt** (generic, no company name, no expected answer):
1. Run the history-only baseline.
2. Browse the candidates and form one economic hypothesis per test, written in `--note`.
3. Test variables one at a time or in small groups sharing a hypothesis.
4. Keep a variable only if it improves the mean validation score by at least the margin (0.003 WAPE, 0.01
   MASE) **and** the gain holds on every fold.
5. Try dropping each kept variable; prefer the smaller set when two are within the margin.
6. Freeze, listing what was kept and dropped with numbers.

**Guards, enforced in code rather than in the prompt:**
- **Validation folds only.** Decisions 2024-09, 2025-03, 2025-09, each 6 months ahead. `forecast/folds.py`
  refuses any fold overlapping the test window (2026-03..2026-08).
- **No leakage.** Each source is cut at its publication lag (company 0, Eurostat 1, FRED 1, Comext 2 months),
  and a discovered event is used only after its `announced_on` date.
- **Tool-call audit.** After each run, the agent's shell commands are scanned for access to the simulator,
  raw data, database files, `.env` or the backtest. All 11 runs were clean.
- **Two model sizes.** Tuning uses Timestral-28M for speed; backtests and live forecasts use Timestral-209M.

## 2. How the variables were tried

The candidate space grew during the day, and the agent's toolbox with it:

| Stage | Runs | What Vibe could test | What it kept |
|---|---|---|---|
| Fixed list, history from 2023 | 1–4 | 5–9 hand-picked variables per target (calendar, French production indices, FRED prices) | demand: German biscuit index; price: cocoa, wheat, palm-oil prices; volume: nothing, then a per-flow sector index at the margin |
| Fixed list + per-flow covariates, history from 2015 | 5–7 | the same, plus each import flow's own sector index (France and origin country), total imports, own unit price; MASE criterion for volume | demand: French working days; price and volume: nothing |
| Screened catalogue + web agent, history from 2015 | 8–10 | 744 public series ranked by `bp screen-vars` (year-over-year correlation, pre-fold data only), searchable with `search-vars`; `discover` and `fetch-series` | demand: working days + German biscuit index; price: cocoa price, total imports and three material-scoped unit values; volume: nothing |

**Effort in numbers** (11 runs, 2026-12-05):

| | Total | Per run |
|---|---|---|
| Wall-clock tuning time | ~30 min | 1.4 to 6.6 min (catalogue run on volume: 6.6 min) |
| Experiments | 246 | 13 to 37 |
| Candidates shown to the agent | | 5–11 on the fixed list; 57 / 87 / 160 seen in the catalogue runs |
| Timestral compute inside experiments | ~7 min | about 1–3 s per experiment (3 folds) with the 28M model |
| Mistral Large 4 tokens | 2.65 M input (2.32 M served from cache, 87 %), 84 k output | 135 k–320 k input, 5–10 k output |
| Web-agent calls by Vibe | 2 | 0, except 2 in the last volume run |

Most of the time is the agent reasoning and re-reading its context, not the forecasting: the experiments are
cheap, and the repeated context is largely cached.

**Outcome on the validation folds**, from the first baseline to the current configuration: demand WAPE
0.0793 → 0.0579 (−27 %), price 0.2146 → 0.2063 (−3.9 %), volume: no covariate gain in four runs. On the
2026-03 backtest (second counted run) the current configurations give demand 6.3 % (history only 5.4 %, seasonal naive 2.8 %),
price 21.6 % (history only 21.8 %), volume 27.1 % (unchanged).

## 3. What went well
- The agent follows the experimental method: one hypothesis per test, recorded; baselines; drop tests;
  written rationales that list kept and dropped variables with numbers.
- It rejects what does not help: calendar effects on import volumes (4 runs out of 4), noisy production
  indices on demand, the 2022 events on volume, the fetched sugar-price and temperature series.
- With the catalogue it found variables nobody had listed (material-scoped import unit values for price),
  and that gain held on the backtest.
- Every step is reconstructible from Langfuse alone, which is how the problems below were found.

## 4. What did not, and how to improve the agent

| Problem seen in the traces | Effect | Improvement |
|---|---|---|
| Kept variables below its own margin (14 flags over 11 runs; all 5 price variables in the last run) | Configurations larger than the rule allows; the demand variables did not hold on the backtest | Enforce the rule in `bp freeze`: refuse a variable whose drop-one ablation is under the margin or not consistent across folds |
| Ablations chained in the same shell command as `bp freeze` | The agent froze before reading the results | Reject `freeze` in a command that also runs experiments; require the freeze to cite the ablation run ids |
| Variables selected with Timestral-28M, used with 209M | A gain at 28M may not transfer (demand: helped on validation, hurt on the backtest) | Re-check the frozen set with 209M on the folds before freezing, or tune with 209M on fewer candidates |
| Three validation folds, 744 candidates | High risk of keeping a lucky variable (multiple comparisons) | More rolling folds, a significance test on per-fold errors (e.g. Diebold–Mariano), and a cap on catalogue tests per run |
| Screening by correlation did not predict validation gains (the agent noted it) | Wasted experiments on chance hits | Screen with a cheap model score (Timestral-5M on one fold) rather than correlation |
| One configuration for 71 heterogeneous import flows | Covariates that help one material add noise to the others | Tune per material group (or per flow), with the existing `@material` scope |
| Turn limit of 12 in the parallel catalogue runs | Runs ended right after freezing, with little time for clean ablations | Budget turns per candidate count; stop on convergence, not on the turn limit |
| Discovered events were announced after every fold | Their value could not be measured; they only adjusted the live plan as scenarios | Done in part: `bp discover --history` found 5 verified dated events usable at 1–2 folds each (none inside the holdout); validation and holdout gains are under the margin (see `reports/vibe_tuning_log.md`). Next: score live plans prospectively as new months are published |
| Results changed between runs on the same data (demand: German index, then working days, then both) | Low reproducibility | Fix the agent's temperature, run 2–3 seeds and freeze only variables chosen consistently |
| Tokens are recorded but not costed; only one Langfuse score (`tuner_audit_clean`) | No cost per run; accuracy not visible in Langfuse | Post the validation and backtest metrics and the token cost as Langfuse scores on each tuning trace |
| The run order is fixed by a script | The agent cannot decide to re-screen, fetch data or skip a target | A planner agent that reads the reports and decides the next step, within the same guards |

Status after the tuning-loop PR (`feat/vibe-loop`, section 5): the first two rows (margin enforced by
`bp freeze`; ablate and freeze in separate turns, through the prompt and `bp ablate`), the 28M/209M transfer row
(every freeze is now scored with 209M on the holdout and compared on the leaderboard) and the cost/score row
(Langfuse scores `val_<metric>`, `holdout_<metric>`, `margin_flags`, plus cost, turns and exit reason on
`tuning_runs`) are **done**. The others are still open.

## 5. The tuning loop (after the hackathon)

The one-run backtest rule ended with the hackathon, so the 2026-03 holdout window became the loop's
evaluation set: the agent tunes on the 3 validation folds, the code scores its freeze on the holdout, and the
leaderboard compares runs. The agent never sees the holdout: no `./bp` command reads it, the worker refuses
`eval`/`backtest`, Vibe's shell gets no Langfuse, ClickHouse or H credentials (the holdout scores are posted to
Langfuse), and the post-run audit flags `bp eval`, `holdout`, `reports`, paths outside the workspace, `curl`,
Python network imports, environment dumps and direct worker access.

| Piece | What it does |
|---|---|
| `bp worker` | One process per loop holding Timestral, the database client and the input caches. The agent's `./bp` is a stdlib client posting to it (about 0.05 s per call instead of 1.5–3 s of process start-up and model load). Parallel targets share it; database access is serialised. |
| caches + batching | Feature reads (`forecast/memo.py`) are cached for the worker's lifetime; the 3 folds of an experiment are predicted in one batch when their shapes match. |
| `./bp ablate` | Scores a set and each drop-one subset in one call (reusing past experiments), one table with gain, per-fold gain and a keep/drop verdict. |
| margin rule | `bp freeze` refuses a set that does not beat history only by the margin on every fold, or (2+ variables) whose drop-one gains are under the margin or not positive on every fold. `--override "<reason>"` is for humans and is written in the rationale; in a tuning session the worker holds the session's metric, margin and agent name (the agent's shell cannot change them) and `freeze` refuses `--override` / `--min-gain`. |
| `bp eval` | Holdout score (Timestral-209M by default) of a set: the frozen set, history only and seasonal naive, stored in `holdout_evals`. `bp tune` runs it after each freeze and posts Langfuse scores. `bp eval --backfill FILE` recorded and scored the 11 runs of 2026-12-05. |
| `bp loop` | Re-screens stale targets, tunes each target (one after the other or `--parallel`) on one worker, then writes `reports/variables.md` and the leaderboard. |
| `bp leaderboard` | `reports/leaderboard.md` / `.csv`, also `GET /api/companies/{id}/tuning-runs`: per run, validation vs holdout, baselines, turns, time, cost, exit reason, margin flags, trace. |
| prompts | The role and rules go in Vibe's system prompt, the task in the prompt file; `--enabled-tools bash`, `--time-limit`, `--max-price` are passed through. Every `./bp` command prints JSON lines (`event` = `result`, `error` or `progress`; the last line is the answer). |

First leaderboard (backfill, 209M on the holdout, each run's own metric, lower is better): on demand the
covariates chosen with the 2015 history did **not** transfer (working days + German index 0.0635, working days
0.0648 vs history only 0.0543); the 2023-history German index run did (0.0567 vs 0.0732). On price the 5
catalogue variables held a small gain (0.2162 vs 0.2184). On volume `matched_sector_fr` (MASE, 2023 history) is
slightly worse than history only (0.9025 vs 0.8971). Seasonal naive beats Timestral on demand (0.0278).

## 6. How to run the loop at noon (8 Dec)

The loop spends Mistral tokens: run it only from noon on 2026-12-08 (Europe/Paris). Each 2026-12-05 run
cost $0.03–0.07, so the price cap is a safety net, not a budget.

Once, before:
```sh
cd backend && uv sync && cd ..   # Python deps; `vibe --version` must say 3.2.1 (MISTRAL_API_KEY in .env)
make db-migrate                  # applies 0007_tuning_eval to the local chDB (never `ARGS=--cloud` without approval)
make leaderboard                 # sanity check: the 11 backfilled runs, no LLM
```

The run, from the repo root:
```sh
make loop
# = uv run --project backend bp loop --targets demand,price,volume --parallel \
#       --max-turns 45 --time-limit 1500 --max-price 1
```

- `--parallel`: the three Vibe sessions run at once on one worker (about 25 min instead of 75).
- `--max-turns 45` / `--time-limit 1500` (25 min) / `--max-price 1` (USD per target): Vibe stops on whichever
  comes first; the prompt asks the agent to freeze a few turns before the turn limit.
- Holdout eval with 209M after each freeze (`--eval-model 28M` is faster, `none` skips it).
- Add `--skip-screen` to skip the deterministic re-screening; `--metric` / `--min-gain` to override the
  per-target criterion.
- One target only: `make loop LOOP_ARGS="--targets price --max-turns 45 --time-limit 1500 --max-price 1"`.

After: the last output line is a JSON summary (per target: frozen set, validation and holdout scores, cost,
exit reason, trace URL); read `reports/leaderboard.md`, check the Langfuse session of each run, then commit
the regenerated reports. Results are in the local chDB only: pushing them to ClickHouse Cloud (and applying
migration 0007 there) needs approval.
