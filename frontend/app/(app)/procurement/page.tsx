import type { Metadata } from "next";
import { ProcurementView } from "@/components/views/ProcurementView";
import { PageTransition } from "@/components/motion/PageTransition";

export const metadata: Metadata = { title: "Procurement" };

export default function Page() {
  return (
    <PageTransition>
      <ProcurementView />
    </PageTransition>
  );
}
