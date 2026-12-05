import type { Metadata } from "next";
import { BacktestView } from "@/components/views/BacktestView";

export const metadata: Metadata = { title: "Backtest" };

export default function Page() {
  return <BacktestView />;
}
