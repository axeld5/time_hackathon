"use client";

import { useRef, type ReactNode } from "react";
import { useInView } from "@/lib/motion";

/** Sets `data-inview` once the block is on screen, so CSS (.grow-x, .rise inside) can start. */
export function Reveal({ children, className, threshold = 0.3 }: { children: ReactNode; className?: string; threshold?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, threshold);
  return (
    <div ref={ref} className={className} data-inview={seen ? "" : undefined}>
      {children}
    </div>
  );
}
