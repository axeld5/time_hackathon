// Hero animation: the logo's three bars stand up at "now", swing into the three rays of a forecast fan,
// then hand over to the fan itself (P10–P90 band, P50 line) drawn in ink. Where P90 need rises above the
// stock cover, an Act square appears with its label. Pure SVG + CSS (globals.css: .hero-*), no JavaScript.
// Shapes are illustrative; the real forecasts are in the app.

const NOW = { x: 380, y: 222 };
const END = 620;

// Seasonal history (illustrative): 24 monthly points from x=20 to NOW.
const HISTORY = Array.from({ length: 25 }, (_, i) => {
  const x = 20 + (i * (NOW.x - 20)) / 24;
  const season = Math.sin((i / 12) * Math.PI * 2 - 0.9) * 22 + Math.sin(i * 1.7) * 6;
  const y = NOW.y + 10 - i * 0.6 - season * (i === 24 ? 0 : 1);
  return [x, i === 24 ? NOW.y : y] as const;
});

// Fan over 6 months: P50 drifts up, the band widens with the horizon.
const FAN = Array.from({ length: 7 }, (_, i) => {
  const x = NOW.x + (i * (END - NOW.x)) / 6;
  const p50 = NOW.y - i * 4 - Math.sin(i * 0.9) * 8;
  const spread = 14 * Math.sqrt(i) + i * 6;
  return { x, p50, p90: p50 - spread * 1.15, p10: p50 + spread };
});

const path = (pts: readonly (readonly [number, number])[]) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
const COVER_Y = 180; // stock cover line, in need units
// First month where P90 need is above the cover (smaller y = more need).
const CROSS = FAN.find((f) => f.p90 < COVER_Y) ?? FAN[FAN.length - 1];

// Rays the bars swing into (towards the P90, P50 and P10 ends of the fan).
const BAR = { w: 22, h: 110, gap: 8 };
const rays = [
  { cls: "bg-act", fill: "var(--act)", end: FAN[6].p90 },
  { cls: "bg-mid", fill: "var(--mid)", end: FAN[6].p50 },
  { cls: "bg-watch", fill: "var(--watch)", end: FAN[6].p10 },
].map((r, i) => {
  const dx = END - NOW.x;
  const dy = r.end - NOW.y;
  const angle = 90 + (Math.atan2(dy, dx) * 180) / Math.PI; // from "pointing up", clockwise
  const len = Math.hypot(dx, dy);
  return { ...r, x: NOW.x + i * (BAR.w + BAR.gap), shift: -i * (BAR.w + BAR.gap), angle, sy: len / BAR.h, delay: i * 90 };
});

const MONTHS = ["Nov", "Dec", "Jan", "Feb", "Mar", "Apr"];

export function HeroFan() {
  const band = `${path(FAN.map((f) => [f.x, f.p90]))} ${FAN.slice()
    .reverse()
    .map((f) => `L${f.x.toFixed(1)},${f.p10.toFixed(1)}`)
    .join(" ")} Z`;
  return (
    <svg
      viewBox="0 0 640 380"
      className="h-auto w-full overflow-visible"
      role="img"
      aria-label="Illustration: the three bars of the BiscuitPilot logo turn into a six-month forecast fan; where the P90 need rises above the stock cover, an Act marker flags the month."
    >
      {/* grid */}
      {[110, 170, 230, 290].map((y) => (
        <line key={y} x1={0} x2={640} y1={y} y2={y} stroke="var(--rule)" strokeWidth={1} opacity={0.5} />
      ))}
      {/* now divider */}
      <line x1={NOW.x} x2={NOW.x} y1={70} y2={330} stroke="var(--ink)" strokeWidth={1} className="hero-fade" style={{ animationDelay: "300ms" }} />
      <text
        x={NOW.x - 6}
        y={64}
        textAnchor="end"
        className="hero-fade fill-[var(--muted)] font-mono text-[10px] uppercase tracking-[0.08em]"
        style={{ animationDelay: "400ms" }}
      >
        history
      </text>
      <text x={NOW.x + 6} y={64} className="hero-fade fill-[var(--ink)] font-mono text-[10px] uppercase tracking-[0.08em]" style={{ animationDelay: "1700ms" }}>
        6-month forecast · P10–P90
      </text>

      {/* history draws itself */}
      <path d={path(HISTORY)} pathLength={1} fill="none" stroke="var(--ink)" strokeWidth={2} className="draw" style={{ animationDuration: "1100ms" }} />

      {/* the fan, in ink */}
      <path d={band} fill="var(--ink)" className="hero-band" />
      <path
        d={path(FAN.map((f) => [f.x, f.p90]))}
        pathLength={1}
        fill="none"
        stroke="var(--muted)"
        strokeWidth={1.25}
        className="draw"
        style={{ animationDelay: "1750ms", animationDuration: "900ms" }}
      />
      <path
        d={path(FAN.map((f) => [f.x, f.p10]))}
        pathLength={1}
        fill="none"
        stroke="var(--muted)"
        strokeWidth={1.25}
        className="draw"
        style={{ animationDelay: "1750ms", animationDuration: "900ms" }}
      />
      <path
        d={path(FAN.map((f) => [f.x, f.p50]))}
        pathLength={1}
        fill="none"
        stroke="var(--ink)"
        strokeWidth={2.5}
        className="draw"
        style={{ animationDelay: "1650ms", animationDuration: "900ms" }}
      />
      <text x={END + 6} y={FAN[6].p90 + 4} className="hero-fade fill-[var(--muted)] font-mono text-[10px]" style={{ animationDelay: "2500ms" }}>
        P90
      </text>
      <text x={END + 6} y={FAN[6].p50 + 4} className="hero-fade fill-[var(--ink)] font-mono text-[10px]" style={{ animationDelay: "2500ms" }}>
        P50
      </text>
      <text x={END + 6} y={FAN[6].p10 + 4} className="hero-fade fill-[var(--muted)] font-mono text-[10px]" style={{ animationDelay: "2500ms" }}>
        P10
      </text>

      {/* stock cover and the month it is not enough */}
      <line
        x1={NOW.x}
        x2={END}
        y1={COVER_Y}
        y2={COVER_Y}
        stroke="var(--ink-2)"
        strokeWidth={1}
        strokeDasharray="4 4"
        className="hero-fade"
        style={{ animationDelay: "2600ms" }}
      />
      <text x={NOW.x + 6} y={COVER_Y + 14} className="hero-fade fill-[var(--ink-2)] font-mono text-[10px]" style={{ animationDelay: "2600ms" }}>
        stock cover
      </text>
      <g className="hero-fade" style={{ animationDelay: "3100ms" }}>
        <line x1={CROSS.x} x2={CROSS.x} y1={CROSS.p90} y2={340} stroke="var(--act)" strokeWidth={1} strokeDasharray="2 3" />
        <rect
          x={CROSS.x - 5}
          y={CROSS.p90 - 5}
          width={10}
          height={10}
          fill="var(--act)"
          className="beat"
          style={{ transformBox: "fill-box", transformOrigin: "center" }}
        />
        <text x={CROSS.x + 10} y={CROSS.p90 - 12} stroke="var(--paper)" strokeWidth={5} paintOrder="stroke" className="fill-[var(--act)] font-mono text-[11px] font-medium uppercase tracking-[0.06em]">
          Act · P90 need above cover
        </text>
      </g>

      {/* month ticks */}
      {MONTHS.map((m, i) => (
        <text
          key={m}
          x={FAN[i + 1].x}
          y={356}
          textAnchor="middle"
          className="hero-fade fill-[var(--muted)] font-mono text-[10px]"
          style={{ animationDelay: `${1800 + i * 60}ms` }}
        >
          {m}
        </text>
      ))}

      {/* the logo's bars: stand up, swing into rays, hand over to the fan */}
      {rays.map((r, i) => (
        <rect
          key={i}
          x={r.x}
          y={NOW.y - BAR.h}
          width={BAR.w}
          height={BAR.h}
          fill={r.fill}
          className="hero-bar"
          style={
            {
              "--shift": `${r.shift}px`,
              "--angle": `${r.angle}deg`,
              "--sx": 2 / BAR.w,
              "--sy": r.sy,
              animationDelay: `${r.delay}ms`,
            } as React.CSSProperties
          }
        />
      ))}
    </svg>
  );
}
