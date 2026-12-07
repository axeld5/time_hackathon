"use client";

// /how-it-works: an 8-scene walkthrough built for recording.
//   ← / →       previous / next scene        space   play / pause
//   ?scene=3    open on a scene              ?autoplay=1   play through on the timeline, then stop on the end card
//   ?speed=0.75 slower (≈ 20 s a scene)      ?at=4000      freeze the scene at 4 s (screenshots)
// Each scene renders from its own clock (`t`), so pause, seek and reduced motion (final frame) are exact.

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ComponentType } from "react";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { cx } from "@/components/ui";
import { useClock, useReducedMotion } from "@/lib/motion";
import { TRACE_SPANS } from "@/lib/story/data";
import type { SceneProps } from "./kit";
import { SceneApprove } from "./SceneApprove";
import { SceneBom } from "./SceneBom";
import { SceneData } from "./SceneData";
import { SceneExplain } from "./SceneExplain";
import { SceneForecast } from "./SceneForecast";
import { SceneH } from "./SceneH";
import { ScenePlan } from "./ScenePlan";
import { SceneVibe } from "./SceneVibe";

interface Scene {
  title: string;
  caption: string;
  /** Scene length in ms at speed 1. Eight scenes = 2:00. */
  ms: number;
  Body: ComponentType<SceneProps>;
}

const SCENES: Scene[] = [
  {
    title: "Data in",
    caption: "Public Eurostat and Comext series and a synthetic company land in ClickHouse: 746 series the agents can search.",
    ms: 14000,
    Body: SceneData,
  },
  {
    title: "Vibe tunes",
    caption: "Mistral Vibe runs experiments on three validation folds and freezes what helps. It never sees the holdout.",
    ms: 17000,
    Body: SceneVibe,
  },
  {
    title: "The H agent browses",
    caption: "H Company's web agent finds dated events. Only verified ones, announced before the decision, are used.",
    ms: 16000,
    Body: SceneH,
  },
  {
    title: "Timestral forecasts",
    caption: "Timestral forecasts demand, import volumes and prices six months ahead, as a P10–P90 fan.",
    ms: 15000,
    Body: SceneForecast,
  },
  {
    title: "Recipe → needs",
    caption: "The bill of materials turns tonnes of biscuit into kilograms of each ingredient, at P50 and at P90.",
    ms: 13000,
    Body: SceneBom,
  },
  {
    title: "The planner proposes",
    caption: "Plain code weighs lead times, P90 safety stock and supplier reliability, and writes purchase proposals.",
    ms: 15000,
    Body: ScenePlan,
  },
  {
    title: "Large 4 explains",
    caption: "Mistral Large 4 writes why, from the plan's own figures and sources. It cannot change a quantity.",
    ms: 16000,
    Body: SceneExplain,
  },
  {
    title: "A human decides",
    caption: "The buyer approves, modifies or rejects. Only approved proposals reach the purchase_orders outbox.",
    ms: 14000,
    Body: SceneApprove,
  },
];

const TOTAL = SCENES.reduce((a, s) => a + s.ms, 0);
const clampScene = (n: number) => Math.min(SCENES.length - 1, Math.max(0, n));
const mmss = (ms: number) => `${Math.floor(ms / 60000)}:${String(Math.floor((ms % 60000) / 1000)).padStart(2, "0")}`;

export function StoryPlayer() {
  const params = useSearchParams();
  const autoplay = params.get("autoplay") === "1";
  const speed = Math.min(3, Math.max(0.25, Number(params.get("speed")) || 1));
  const atParam = params.get("at") != null ? Number(params.get("at")) : NaN;
  const frozenAt = Number.isFinite(atParam) ? Math.max(0, atParam) : null;
  const reduced = useReducedMotion();

  const [idx, setIdx] = useState(() => clampScene((Number(params.get("scene")) || 1) - 1));
  const [playing, setPlaying] = useState(frozenAt == null);
  const scene = SCENES[idx];
  const seekRef = useRef<(ms: number) => void>(() => {});

  // Opening a scene always plays it from its start: a stopped clock would leave the new scene on its empty frame.
  const go = useCallback((n: number) => {
    const next = clampScene(n);
    setIdx(next);
    setPlaying(true);
    seekRef.current(0);
    const url = new URL(window.location.href);
    url.searchParams.set("scene", String(next + 1));
    url.searchParams.delete("at");
    window.history.replaceState(null, "", url);
  }, []);

  // End of a scene: in autoplay, move on (and stop on the last one); otherwise hold the final frame.
  const onTick = (ms: number) => {
    if (ms * speed < scene.ms) return;
    if (autoplay && idx < SCENES.length - 1) go(idx + 1);
    else setPlaying(false);
  };
  const { t, seek } = useClock(playing, (frozenAt ?? 0) / speed, onTick);
  useEffect(() => {
    seekRef.current = seek;
  }, [seek]);
  const sceneT = reduced ? scene.ms : Math.min(scene.ms, t * speed);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // Leave typing and browser shortcuts alone (Alt/Cmd + arrow is history navigation).
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.target instanceof HTMLElement && (e.target.isContentEditable || e.target.closest("input, textarea, select"))) return;
      switch (e.key) {
        case "ArrowRight":
        case "PageDown":
          e.preventDefault();
          if (idx < SCENES.length - 1) go(idx + 1);
          break;
        case "ArrowLeft":
        case "PageUp":
          e.preventDefault();
          if (idx > 0) go(idx - 1);
          break;
        case " ":
          e.preventDefault();
          if (!playing && t * speed >= scene.ms) seek(0);
          setPlaying((p) => !p);
          break;
        case "Home":
          e.preventDefault();
          go(0);
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, idx, playing, t, speed, scene.ms, seek]);

  // While autoplaying, the controls and the pointer hide after 2 s without a mouse move (clean recording).
  const [idle, setIdle] = useState(false);
  useEffect(() => {
    if (!autoplay) return;
    let timer = setTimeout(() => setIdle(true), 2000);
    const wake = () => {
      setIdle(false);
      clearTimeout(timer);
      timer = setTimeout(() => setIdle(true), 2000);
    };
    window.addEventListener("mousemove", wake);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("mousemove", wake);
    };
  }, [autoplay]);

  const elapsed = SCENES.slice(0, idx).reduce((a, s) => a + s.ms, 0) + sceneT;
  const { Body } = scene;

  return (
    <div className={cx("flex h-dvh min-h-[720px] flex-col overflow-hidden bg-paper", idle && playing && "cursor-none")}>
      {/* progress: one segment per scene */}
      <div
        className="flex h-[3px] shrink-0 gap-[3px] bg-paper"
        role="progressbar"
        aria-label="Walkthrough progress"
        aria-valuemin={0}
        aria-valuemax={TOTAL}
        aria-valuenow={Math.round(elapsed)}
      >
        {SCENES.map((s, i) => (
          <div key={s.title} className="relative flex-1 bg-canvas" style={{ flexGrow: s.ms }}>
            <div className="absolute inset-y-0 left-0 bg-ink" style={{ width: `${i < idx ? 100 : i === idx ? (sceneT / s.ms) * 100 : 0}%` }} />
          </div>
        ))}
      </div>

      <header className="flex h-14 shrink-0 items-center gap-8 border-b border-line px-10">
        <Logo />
        <p className="font-mono text-[12px] text-muted">
          How it works · <span className="text-ink tabular">{String(idx + 1).padStart(2, "0")}</span> / {String(SCENES.length).padStart(2, "0")}
        </p>
        <div className="ml-auto flex items-center gap-6 text-[13px]">
          <Link href="/" className="text-muted transition-colors hover:text-ink">
            Home
          </Link>
          <Link href="/control-tower" className="text-muted transition-colors hover:text-ink">
            Control Tower
          </Link>
          <ThemeToggle />
        </div>
      </header>

      <main id="content" className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_268px] gap-8 px-10 pb-6 pt-7">
        {/* Announce the scene change only: the scene body re-renders on every clock tick. */}
        <p className="sr-only" aria-live="polite">
          Scene {idx + 1} of {SCENES.length}: {scene.title}. {scene.caption}
        </p>
        <section key={idx} aria-label={scene.title} className="flex min-h-0 flex-col">
          <div className="mb-6 grid grid-cols-[auto_minmax(0,1fr)] items-end gap-x-6">
            <span className="rise font-mono text-[64px] font-medium leading-[0.8] tracking-[-0.04em] text-muted-2 tabular">
              {String(idx + 1).padStart(2, "0")}
            </span>
            <div className="min-w-0">
              <h1 className="rise text-[40px] font-medium leading-none tracking-[-0.04em] text-ink" style={{ animationDelay: "80ms" }}>
                {scene.title}
              </h1>
              <p className="rise mt-2.5 max-w-3xl text-[16px] leading-snug text-ink-2" style={{ animationDelay: "160ms" }}>
                {scene.caption}
              </p>
            </div>
          </div>
          <div className="fade-in min-h-0 flex-1" style={{ animationDelay: "120ms" }}>
            <Body t={sceneT} />
          </div>
        </section>
        <TracePanel idx={idx} progress={sceneT / scene.ms} />
      </main>

      <footer
        className={cx("flex h-[52px] shrink-0 items-center gap-6 border-t border-line px-10 transition-opacity duration-500", idle && playing && "opacity-0")}
      >
        <div className="flex items-center gap-1">
          <CtrlButton label="Previous scene (←)" onClick={() => go(idx - 1)} disabled={idx === 0}>
            ◂
          </CtrlButton>
          <CtrlButton
            label={playing ? "Pause (space)" : "Play (space)"}
            onClick={() => {
              if (!playing && t * speed >= scene.ms) seek(0);
              setPlaying((p) => !p);
            }}
          >
            {playing ? "❚❚" : "▶"}
          </CtrlButton>
          <CtrlButton label="Next scene (→)" onClick={() => go(idx + 1)} disabled={idx === SCENES.length - 1}>
            ▸
          </CtrlButton>
        </div>
        <ol className="flex min-w-0 flex-1 gap-1">
          {SCENES.map((s, i) => (
            <li key={s.title} className="min-w-0 flex-1">
              <button
                type="button"
                onClick={() => go(i)}
                aria-current={i === idx ? "step" : undefined}
                className={cx(
                  "block w-full truncate border-t py-1.5 text-left font-mono text-[11px] transition-colors",
                  i === idx ? "border-ink text-ink" : "border-line text-muted hover:text-ink",
                )}
              >
                {String(i + 1).padStart(2, "0")} {s.title}
              </button>
            </li>
          ))}
        </ol>
        <p className="font-mono text-[11.5px] tabular text-muted">
          {mmss(elapsed)} / {mmss(TOTAL)}
          {autoplay ? " · autoplay" : ""}
        </p>
      </footer>
    </div>
  );
}

function CtrlButton({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled?: boolean; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className="grid size-8 place-items-center border border-line text-[12px] text-ink transition-colors hover:border-ink hover:bg-paper-2 disabled:opacity-30"
    >
      {children}
    </button>
  );
}

/** Langfuse panel: the traces each step leaves behind, accumulating as the story advances. */
function TracePanel({ idx, progress }: { idx: number; progress: number }) {
  const scene = idx + 1;
  const spans = TRACE_SPANS.filter((s) => s.scene < scene || (s.scene === scene && progress > 0.18));
  const ofScene = TRACE_SPANS.filter((s) => s.scene === scene);
  return (
    <aside aria-label="Langfuse traces" className="flex min-h-0 flex-col border-l border-line pl-6">
      <div className="flex items-baseline justify-between">
        <p className="label !text-ink">Langfuse</p>
        <p className="font-mono text-[11px] tabular text-muted">{spans.length} traces</p>
      </div>
      <p className="mt-1 text-[12px] leading-snug text-muted">
        Every agent run, experiment and explanation is traced; the decision is attached to its explanation.
      </p>
      <ul className="mt-4 min-h-0 flex-1 space-y-0 overflow-hidden">
        {spans.map((s) => {
          const current = s.scene === scene;
          const k = ofScene.indexOf(s);
          const body = (
            <>
              <span className="flex items-center gap-2">
                <span aria-hidden className={cx("inline-block h-1.5 w-1.5", current ? "bg-ink" : "bg-muted-2")} />
                <span className={cx("truncate font-mono text-[12px]", current ? "text-ink" : "text-ink-2")}>{s.name}</span>
                {s.href && (
                  <span aria-hidden className="ml-auto text-[11px] text-muted">
                    ↗
                  </span>
                )}
              </span>
              <span className="block truncate pl-3.5 text-[11.5px] text-muted">{s.detail}</span>
            </>
          );
          return (
            <li key={s.name} className={cx("border-b border-line py-2", current && "rise")} style={current ? { animationDelay: `${k * 260}ms` } : undefined}>
              {s.href ? (
                <a href={s.href} target="_blank" rel="noopener noreferrer" className="block hover:bg-paper-2">
                  {body}
                </a>
              ) : (
                body
              )}
            </li>
          );
        })}
        {!spans.length && <li className="py-2 font-mono text-[11.5px] text-muted-2">Loading data is plain ETL: nothing to trace yet.</li>}
      </ul>
      <p className="mt-3 font-mono text-[10.5px] leading-relaxed text-muted-2">Story built from reports/ · figures real, shapes illustrative</p>
    </aside>
  );
}
