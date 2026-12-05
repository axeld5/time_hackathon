import type { Metadata } from "next";
import { ProcurementView } from "@/components/views/ProcurementView";

export const metadata: Metadata = { title: "Approvisionnement" };

export default function Page() {
  return <ProcurementView />;
}
