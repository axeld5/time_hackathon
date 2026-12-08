import type { Metadata } from "next";
import { Landing } from "@/components/landing/Landing";
import { PageTransition } from "@/components/motion/PageTransition";

export const metadata: Metadata = { title: { absolute: "BiscuitPilot · Forecast, then prescribe" } };

export default function Page() {
  return (
    <PageTransition>
      <Landing />
    </PageTransition>
  );
}
