import type { Metadata } from "next";
import { OverviewView } from "@/components/views/OverviewView";
import { PageTransition } from "@/components/motion/PageTransition";

export const metadata: Metadata = { title: "Overview" };

export default function Page() {
  return (
    <PageTransition>
      <OverviewView />
    </PageTransition>
  );
}
