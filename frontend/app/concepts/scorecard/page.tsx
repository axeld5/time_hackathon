import type { Metadata } from "next";
import { ConceptScorecard } from "@/components/concepts/ConceptScorecard";

export const metadata: Metadata = { title: "Supplier Scorecard" };

export default function Page() {
  return <ConceptScorecard />;
}
