# BiscuitPilot design system

The tokens live in `app/globals.css`. This page describes them; the stylesheet is the source of truth.

## Rules

1. **Paper and ink.** Warm cream paper with black ink in light, warm near-black paper with cream ink in dark. No blue-grey, no pure `#000` or `#fff` for surfaces and text.
2. **Colour signals risk and nothing else.** Act (red-orange) means a decision is needed, Watch (amber) means keep an eye on it. Healthy items stay neutral. There is no green.
3. **Rules, not cards.** Sections are separated by 1px rules. No shadows (the Tailwind shadow utilities are neutralised) and square corners everywhere (`border-radius: 0` is forced globally).
4. **Type.** Geist for text, Geist Mono for labels, figures and data. Section labels are mono, 11px, uppercase (`.label`); key figures use `.figure`; numbers in columns use `.tabular`.
5. **Risk is never colour alone.** A risk colour comes with a label, a square, a grade letter or a size.

## Tokens

Light values are set in `:root`, dark values under `:root[data-theme="dark"]`. The names are the same in both themes. Each token is also a Tailwind colour (`bg-paper`, `text-muted`, `border-line`, ...) through `@theme inline`.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--paper` | `#fbf8f2` | `#201c18` | Main surface (`bg-paper`, `bg-surface`) |
| `--paper-2` | `#f4efe6` | `#2a241f` | Side panels, row hover (`bg-paper-2`, `bg-bg`) |
| `--canvas` | `#ede7dc` | `#352d25` | Bar tracks, neutral fills |
| `--rule` | `#e6dfd2` | `#85776a` | 1px separators (`border-line`, `border-rule`) |
| `--ink` | `#1c1a17` | `#f3e8d8` | Text, primary buttons, focus outline |
| `--ink-2` | `#45403a` | `#e1d1bf` | Secondary text |
| `--muted` | `#6e675d` | `#c4b19b` | Labels, captions, axis ticks |
| `--muted-2` | `#9a9287` | `#b5a28e` | Faint detail, dashed reference lines |
| `--act` | `#e8430f` | `#ff774f` | Act: fills, squares and text |
| `--watch` | `#f5b50b` | `#efb747` | Watch: fills and squares |
| `--mid` | `#f27a0c` | `#fa9944` | Middle bar of the logo, nothing else |
| `--ok` | `#c9c1b4` | `#a18d77` | Healthy squares and bars (neutral) |
| `--on-watch` | `#1c1a17` | `#201c18` | Text on a Watch fill |
| `--act-tint` | `#fbdccf` | `#47271e` | Heat cell at Act level |
| `--watch-tint` | `#fcecc0` | `#3e3020` | Heat cell at Watch level |
| `--crit-bg` | `#fde3d8` | `#4a2a20` | Error and "worse" backgrounds (`bg-crit-bg`) |
| `--warn-bg` | `#fdf0cc` | `#45341f` | Warning background (`bg-warn-bg`) |
| `--warn-ink` | `#8a5d00` | `#f5c46b` | Text on `--warn-bg` |
| `--scrim` | `#1c1a17` | `#100d0b` | Backdrop behind drawers and dialogs, used at 20–50% |
| `--halo` | `#ffffff` | `#201c18` | Ring around chart dots and map markers |
| `--series-1` … `--series-5` | `#1c1a17` `#6e675d` `#9a9287` `#c9c1b4` `#45403a` | `#f3e8d8` `#b5a28e` `#94836f` `#7d6f61` `#d8c8b4` | Chart series, a neutral ink ramp |
| `--grid`, `--axis` | `#e6dfd2` | `#85776a` | Chart grid and axis lines (follow `--rule`) |
| `--reference` | `#c9c1b4` | `#a18d77` | Highlighted period in a chart, used at 14% |
| `--chart-hover` | ink at 4% | ink at 4% | Hover band behind bars |
| `--map-high` / `--map-medium` / `--map-low` | `#dc3c3d` / `#e09400` / `#0aac23` | Act / Watch / `--ok` | Supplier map markers |
| `--map-site` | `#0d2340` | `#f3e8d8` | Production site marker |

The legacy utility names (`navy-*`, `caramel-*`, `good-*`, `warn-*`, `crit-*`) point at these tokens. Use the names above in new code.

The light map markers keep the colours they had before the palette was introduced, including a green for low risk. They are the one place that departs from rule 2; the dark theme already uses Act, Watch and neutral.

### Contrast

Dark theme, WCAG ratios computed from the token values:

| Pair | Ratio |
|---|---|
| ink on paper / paper-2 / canvas | 13.98 / 12.66 / 11.17 |
| ink-2 on paper / paper-2 | 11.34 / 10.27 |
| muted on paper / paper-2 / canvas | 8.15 / 7.38 / 6.51 |
| muted-2 on paper / paper-2 | 6.87 / 6.22 |
| act on paper / paper-2 / act-tint / crit-bg | 6.45 / 5.84 / 5.08 / 4.87 |
| watch on paper | 9.30 |
| paper on act (buttons, grades) | 6.45 |
| on-watch on watch | 9.30 |
| warn-ink on warn-bg | 7.36 |
| rule on paper / paper-2 / canvas | 3.90 / 3.53 / 3.12 |
| ok on paper | 5.31 |
| series 2 / 3 / 4 / 5 on paper | 6.87 / 4.62 / 3.48 / 10.35 |

Text needs 4.5:1 against its surface; large figures, rules, controls and chart marks need 3:1.

The light theme predates these targets. Ink, ink-2 and muted pass. `--muted-2` text (2.90), Act text on paper (3.78) and on its tint (3.10), paper text on an Act fill (3.78), and the rule (1.25) do not.

## Picking a colour in a component

- Use a token, through a Tailwind utility (`text-ink`, `bg-paper-2`, `border-line`) or `var(--token)` in inline styles and SVG attributes. Never write a hex or `rgb()` value in a component: it will not follow the theme.
- Start neutral. Surfaces are `paper`, `paper-2` or `canvas`; text is `ink`, `ink-2`, `muted` or `muted-2`.
- Reach for `act` or `watch` only when the thing displayed is at that risk level. Text on a Watch fill uses `on-watch`; text on an Act or ink fill uses `paper`.
- Charts take their colours from `components/charts/common.tsx` (`SERIES`, `INK`, `GRID`, `AXIS`, `TICK`, `PAPER`, `HALO`, `ACT`, `WATCH`). These constants are `var(--token)` strings, so recharts SVG follows the theme without re-rendering. Series use the neutral ramp; Act and Watch mark risk in a chart, such as a stock-out.
- If a new role is needed, add a token with a light and a dark value in `globals.css`, map it in `@theme inline` if a utility is useful, add it to the table above, and compute its contrast.

## Theme

- The theme is the `data-theme` attribute on `<html>`: `light` or `dark`. `color-scheme` is set with it, so native controls and scrollbars follow.
- An inline script in the `<head>` of `app/layout.tsx` sets the attribute before the first paint. It reads `localStorage["biscuitpilot-theme"]`; without a stored choice it follows `prefers-color-scheme`. `<html>` carries `suppressHydrationWarning` because the attribute is not known on the server.
- `components/ThemeToggle.tsx` is the button in the top bar. It flips the attribute and stores the choice, which then wins over the operating system. While nothing is stored, the page follows a change of the system setting live.
- The switch is animated with the View Transitions API: the new theme is revealed in a circle that grows from the toggle over 450 ms. Without `document.startViewTransition`, or with `prefers-reduced-motion: reduce`, the theme switches instantly. There is no global colour transition.
- The `theme-color` meta tag cannot read CSS variables. It repeats the two `--paper` values in `app/layout.tsx` and follows the operating system, not the stored choice.

## Motion

Motion makes the product feel alive without adding colour. Ink, rules, type and scale move; a colour never changes
meaning while it animates. Every animation stops under `prefers-reduced-motion: reduce`: CSS animations are switched off in
the reduced-motion block of `globals.css`, and the JavaScript ones read `useReducedMotion()` (`lib/motion.ts`) and show
their final state at once.

| Where | What | How |
|---|---|---|
| Every route | The old page leaves in 140 ms, the new one rises 14 px with a short blur in 420 ms. The header stays put. | React `<ViewTransition>` in each `page.tsx` (`components/motion/PageTransition.tsx`), classes `.page-enter` / `.page-exit`. `<Link>` navigations animate; browser back/forward does not. |
| Theme toggle | The new theme is revealed in a circle from the toggle (450 ms). | View Transitions API, `ThemeToggle.tsx`. |
| Key figures | Count up from zero when they come into view (1.1 s, ease-out). | `CountUp` (`components/motion/CountUp.tsx`); `KpiTile` and the Control Tower headline use it for string values. The server renders the final value. |
| Key charts | Series draw in once (900 ms). | `useChartAnimation()` in `components/charts/common.tsx`: overview demand, backtest bars and holdout, experiment timeline, material flow. Other charts stay still. |
| Control Tower grid | Cells appear in a diagonal stagger (35 ms a step). | `.cell-reveal` with an inline `animation-delay`. |
| Loading | Placeholders shaped like the content (figures, chart, rows, heat grid) with a slow sheen. | `components/motion/Skeleton.tsx`, `.skeleton`. |
| Landing | Logo bars swing into a forecast fan; the fan, the stock line and the Act marker draw in; the pipeline packet runs along its rule; holdout bars grow when scrolled into view; the stack strip scrolls. | `components/landing/*`, `.hero-*`, `.draw`, `.packet`, `.grow-x`, `.marquee`. |
| `/how-it-works` | Each scene is a pure function of its clock `t`, so pause, seek (`?at=`) and reduced motion are exact. | `components/story/*`, `useClock()`. |

Rules of thumb:

- Ease out for entrances (`--ease-out`), ease in-out for things that travel (`--ease-in-out`). Exits are faster than entrances.
- Move 14–24 px at most. Prefer opacity, a short blur or a drawn stroke to large movements.
- A pulsing square (`.beat`) marks a live risk or a running job. It always sits next to a label.
- No animated colour shifts, no shadows, no rounded corners, even mid-animation.
