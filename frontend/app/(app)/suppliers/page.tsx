import type { Metadata } from "next";
import { SuppliersView } from "@/components/views/SuppliersView";
import { PageTransition } from "@/components/motion/PageTransition";

export const metadata: Metadata = { title: "Suppliers" };

export default function Page() {
  return (
    <PageTransition>
      <SuppliersView />
    </PageTransition>
  );
}
