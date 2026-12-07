"use client";

// Motion helpers shared by the landing page, the /how-it-works player and the app. Every animation checks
// prefers-reduced-motion: with it, the final state is shown at once.

import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type RefObject } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

function subscribeReduced(onChange: () => void) {
  const mq = matchMedia(QUERY);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

/** True when the user asked the system to reduce motion. False on the server. */
export function useReducedMotion(): boolean {
  return useSyncExternalStore(
    subscribeReduced,
    () => matchMedia(QUERY).matches,
    () => false,
  );
}

/** Same check outside React (event handlers, effects). */
export const prefersReducedMotion = () => typeof window !== "undefined" && matchMedia(QUERY).matches;

/** True once the element has been at least `threshold` visible (stays true). */
export function useInView<T extends Element>(ref: RefObject<T | null>, threshold = 0.25): boolean {
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setSeen(true);
          io.disconnect();
        }
      },
      { threshold },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [ref, seen, threshold]);
  return seen;
}

export const easeOutCubic = (x: number) => 1 - Math.pow(1 - x, 3);
export const easeInOutCubic = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));

/** Progress 0..1 of `t` inside the window [start, start + duration], eased. */
export function phase(t: number, start: number, duration: number, ease: (x: number) => number = easeOutCubic): number {
  if (duration <= 0) return t >= start ? 1 : 0;
  return ease(clamp01((t - start) / duration));
}

/** Longest frame the clock counts: a hidden tab gets no frames, so its gap is skipped, not played. */
const MAX_FRAME_MS = 100;

/**
 * A clock in milliseconds that runs while `playing`. `seek(ms)` jumps to a time (and keeps running if playing).
 * Ticks at most every `stepMs` to keep re-renders cheap; `onTick` runs on each tick (outside render).
 * The clock advances by frame deltas capped at `MAX_FRAME_MS`, so a hidden tab (no animation frames) pauses it
 * instead of jumping to the end of the scene when the tab comes back.
 */
export function useClock(playing: boolean, initial = 0, onTick?: (ms: number) => void, stepMs = 33): { t: number; seek: (ms: number) => void } {
  const [t, setT] = useState(initial);
  const [version, setVersion] = useState(0);
  const now = useRef(initial);
  const epoch = useRef(0);
  const tickRef = useRef(onTick);
  useEffect(() => {
    tickRef.current = onTick;
  });

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = 0;
    let prev = performance.now();
    const mine = epoch.current;
    const tick = (ts: number) => {
      if (epoch.current !== mine) return; // a seek happened: the next effect run owns the clock
      now.current += Math.min(MAX_FRAME_MS, Math.max(0, ts - prev));
      prev = ts;
      if (ts - last >= stepMs) {
        last = ts;
        setT(now.current);
        tickRef.current?.(now.current);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, stepMs, version]);

  const seek = useCallback((ms: number) => {
    epoch.current += 1;
    now.current = ms;
    setT(ms);
    setVersion((v) => v + 1);
  }, []);

  return { t, seek };
}
