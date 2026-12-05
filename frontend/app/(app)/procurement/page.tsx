import type { Metadata } from "next";
import { ProcurementView } from "@/components/views/ProcurementView";

export const metadata: Metadata = { title: "Procurement" };

export default function Page() {
  return <ProcurementView />;
}
