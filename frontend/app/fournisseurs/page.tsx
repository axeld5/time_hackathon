import type { Metadata } from "next";
import { SuppliersView } from "@/components/views/SuppliersView";

export const metadata: Metadata = { title: "Fournisseurs" };

export default function Page() {
  return <SuppliersView />;
}
