import { cx } from "@/components/ui";

// Loading placeholders shaped like the content they stand for (figures, chart, rows, heat grid), on the paper
// tokens. The sheen (`.skeleton`, globals.css) stops with prefers-reduced-motion.

function Bar({ className, style }: { className?: string; style?: React.CSSProperties }) {
  return <span aria-hidden className={cx("skeleton block", className)} style={style} />;
}

function Status({ label }: { label: string }) {
  return (
    <span className="sr-only" role="status">
      {label}
    </span>
  );
}

/** A row of key figures (KpiTile / Headline). */
export function SkeletonFigures({ count = 4, label = "Loading figures" }: { count?: number; label?: string }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
      <Status label={label} />
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="border-t border-line pt-3">
          <Bar className="h-8 w-24" />
          <Bar className="mt-2.5 h-3 w-32" />
          <Bar className="mt-1.5 h-2.5 w-20 opacity-60" />
        </div>
      ))}
    </div>
  );
}

/** A line chart: axis, grid and a faint band where the series will be. */
export function SkeletonChart({ height = 280, label = "Loading chart" }: { height?: number; label?: string }) {
  return (
    <div className="relative border-b border-line" style={{ height }}>
      <Status label={label} />
      <div className="absolute inset-0 flex flex-col justify-between py-2">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} aria-hidden className="block h-px w-full bg-line opacity-60" />
        ))}
      </div>
      <svg aria-hidden className="absolute inset-0 h-full w-full" viewBox="0 0 100 40" preserveAspectRatio="none">
        <path d="M0,28 C12,24 20,30 32,22 S52,14 64,18 S84,10 100,12 L100,24 C84,22 70,30 58,28 S40,34 28,32 S10,36 0,34 Z" className="skeleton-fill" />
      </svg>
    </div>
  );
}

/** List rows: a square, a title and a line of text. */
export function SkeletonRows({ rows = 4, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div>
      <Status label={label} />
      <ul className="border-t border-line">
        {Array.from({ length: rows }, (_, i) => (
          <li key={i} className="flex items-center gap-3 border-b border-line py-3">
            <Bar className="h-2 w-2" />
            <div className="min-w-0 flex-1">
              <Bar className="h-3" style={{ width: `${46 - (i % 3) * 9}%` }} />
              <Bar className="mt-1.5 h-2.5 opacity-60" style={{ width: `${78 - (i % 2) * 14}%` }} />
            </div>
            <Bar className="h-5 w-16" />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The Control Tower heat grid: headline, then rows of cells. */
export function SkeletonGrid({ rows = 10, cols = 8 }: { rows?: number; cols?: number }) {
  return (
    <div>
      <Status label="Loading the plan" />
      <div className="mb-5 flex items-end justify-between gap-8">
        <div>
          <Bar className="h-2.5 w-60" />
          <Bar className="mt-2.5 h-7 w-[420px] max-w-full" />
        </div>
        <div className="hidden gap-8 md:flex">
          {[0, 1, 2, 3].map((i) => (
            <div key={i}>
              <Bar className="h-6 w-16" />
              <Bar className="mt-1.5 h-2.5 w-24 opacity-60" />
            </div>
          ))}
        </div>
      </div>
      <div className="grid gap-[3px]" style={{ gridTemplateColumns: `180px repeat(${cols - 1}, minmax(0, 1fr))` }}>
        {Array.from({ length: rows * cols }, (_, i) => (
          <Bar key={i} className={cx("h-7", i % cols === 0 && "opacity-70")} style={{ animationDelay: `${(i % cols) * 60 + Math.floor(i / cols) * 40}ms` }} />
        ))}
      </div>
    </div>
  );
}
