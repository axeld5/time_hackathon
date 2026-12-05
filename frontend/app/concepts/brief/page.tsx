import type { Metadata } from "next";
import { ConceptBrief } from "@/components/concepts/ConceptBrief";

export const metadata: Metadata = { title: "Morning Brief" };

export default function Page() {
  return <ConceptBrief />;
}
