import type { Metadata } from "next";
import { BacktestView } from "@/components/views/BacktestView";
import { PageTransition } from "@/components/motion/PageTransition";

export const metadata: Metadata = { title: "Backtest" };

export default function Page() {
  return (
    <PageTransition>
      <BacktestView />
    </PageTransition>
  );
}
