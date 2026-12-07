"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { easeOutCubic, prefersReducedMotion } from "@/lib/motion";

// Count-up for a formatted figure ("€1.74M", "4,880 t", "−33 %", "246"): the first number in the string
// counts from zero once the figure is on screen, the prefix and suffix stay. The server renders the final
// text, so without JavaScript or with reduced motion the real value is shown at once.

const NUM = /[-+−]?\d[\d,]*(?:\.\d+)?/;
const useIsoLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;

function parse(text: string) {
  const m = NUM.exec(text);
  if (!m) return null;
  const raw = m[0];
  const negative = raw.startsWith("-") || raw.startsWith("−");
  const sign = raw.match(/^[-+−]/)?.[0] ?? "";
  const digits = raw.replace(/^[-+−]/, "");
  const decimals = digits.includes(".") ? digits.split(".")[1].length : 0;
  const value = Number(digits.replaceAll(",", "")) * (negative ? -1 : 1);
  return { before: text.slice(0, m.index), after: text.slice(m.index + raw.length), sign, decimals, grouping: digits.includes(","), value };
}

function render(p: NonNullable<ReturnType<typeof parse>>, v: number) {
  const abs = Math.abs(v).toLocaleString("en-GB", {
    minimumFractionDigits: p.decimals,
    maximumFractionDigits: p.decimals,
    useGrouping: p.grouping,
  });
  return `${p.before}${p.sign}${abs}${p.after}`;
}

export function CountUp({ value, duration = 1100, delay = 0, className }: { value: string | number; duration?: number; delay?: number; className?: string }) {
  const text = String(value);
  const [shown, setShown] = useState(text);
  const ref = useRef<HTMLSpanElement>(null);

  useIsoLayoutEffect(() => {
    const p = parse(text);
    const el = ref.current;
    if (!p || !el || prefersReducedMotion() || p.value === 0) {
      setShown(text);
      return;
    }
    setShown(render(p, 0));
    let raf = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = () => {
      const start = performance.now();
      const tick = (now: number) => {
        const x = Math.min(1, (now - start) / duration);
        setShown(x >= 1 ? text : render(p, p.value * easeOutCubic(x)));
        if (x < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    };
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        io.disconnect();
        timer = setTimeout(run, delay);
      }
    });
    io.observe(el);
    return () => {
      io.disconnect();
      if (timer) clearTimeout(timer);
      cancelAnimationFrame(raf);
    };
  }, [text, duration, delay]);

  return (
    <span ref={ref} className={className}>
      {/* the final value for assistive technology, the counting one for the eye */}
      <span className="sr-only">{text}</span>
      <span aria-hidden className="tabular">
        {shown}
      </span>
    </span>
  );
}
