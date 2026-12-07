import { cx } from "@/components/ui";
import { BOM } from "@/lib/story/data";
import { appear, phase, slideIn, Tag, type SceneProps } from "./kit";

// Scene 5 — BOM to needs: one tonne of biscuit splits into shell and filling, then into kilograms of each
// ingredient (the recipe, lib/reference.ts). The forecast flows through it at P50 and at P90.

const MAX_KG = 325;

export function SceneBom({ t }: SceneProps) {
  return (
    <div className="grid h-full grid-cols-[260px_minmax(0,1fr)_300px] items-center gap-10">
      <div style={appear(t, 0)}>
        <Tag>forecast demand</Tag>
        <p className="mt-3 text-[28px] font-medium leading-tight tracking-[-0.03em] text-ink">{BOM.product}</p>
        <p className="figure mt-6 text-[64px] leading-none text-ink">1 t</p>
        <p className="mt-2 text-[13px] text-ink-2">per tonne of finished biscuit, month by month, at P50 and at P90</p>
        <div className="mt-6 h-px origin-left bg-ink" style={{ transform: `scaleX(${phase(t, 900, 900)})` }} />
      </div>

      <div className="flex flex-col gap-8">
        {BOM.components.map((c, ci) => {
          const s0 = 1400 + ci * 2600;
          return (
            <div key={c.name} style={slideIn(t, s0, 500)}>
              <div className="flex items-baseline justify-between border-b border-ink pb-1.5">
                <span className="text-[18px] font-medium text-ink">{c.name}</span>
                <span className="font-mono text-[13px] text-ink">{c.kg} kg</span>
              </div>
              <ul className="mt-2 space-y-1.5">
                {c.lines.map((l, i) => {
                  const s = s0 + 500 + i * 380;
                  const risky = "risk" in l && l.risk;
                  return (
                    <li key={l.id + c.name} className="grid grid-cols-[170px_minmax(0,1fr)_72px] items-center gap-3" style={appear(t, s, 350, 6)}>
                      <span className={cx("flex items-center gap-2 text-[13.5px]", risky ? "font-medium text-ink" : "text-ink-2")}>
                        {risky && <span aria-hidden className="inline-block h-2 w-2 bg-watch" />}
                        {l.name}
                        {risky && <span className="font-mono text-[10px] uppercase tracking-[0.06em] text-muted">watch</span>}
                      </span>
                      <span className="h-2 bg-canvas">
                        <span
                          className={cx("block h-full", risky ? "bg-ink" : "bg-muted-2")}
                          style={{ width: `${(l.kg / MAX_KG) * 100 * phase(t, s + 150, 700)}%` }}
                        />
                      </span>
                      <span className="text-right font-mono text-[12.5px] tabular text-ink">{l.kg} kg</span>
                    </li>
                  );
                })}
                <li className="font-mono text-[11px] text-muted" style={appear(t, s0 + 2200)}>
                  + {c.more} smaller lines
                </li>
              </ul>
            </div>
          );
        })}
      </div>

      <div className="space-y-5" style={appear(t, 7200, 600)}>
        <div className="border-t border-ink pt-3">
          <p className="label">Need, per ingredient and month</p>
          <p className="mt-3 font-mono text-[15px] leading-relaxed text-ink">
            need<sub>P50</sub> = demand<sub>P50</sub> × recipe
            <br />
            need<sub>P90</sub> = demand<sub>P90</sub> × recipe
          </p>
        </div>
        <p className="text-[14px] leading-snug text-ink-2">
          {BOM.ingredients} ingredients. Shared lines (palm oil, cocoa, lecithin, vanillin) add up across shell and filling. Hazelnuts are 52 kg a tonne, from
          three origins, one of them now on watch.
        </p>
        <p className="font-mono text-[11px] text-muted" style={appear(t, 9000)}>
          computed by the backend (prescribe/needs), stored in ClickHouse
        </p>
      </div>
    </div>
  );
}
