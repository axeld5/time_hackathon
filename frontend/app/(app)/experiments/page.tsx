import type { Metadata } from "next";
import { ExperimentsView } from "@/components/views/ExperimentsView";
import { PageTransition } from "@/components/motion/PageTransition";

export const metadata: Metadata = { title: "Experiments" };

export default function Page() {
  return (
    <PageTransition>
      <ExperimentsView />
    </PageTransition>
  );
}
