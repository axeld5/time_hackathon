import type { Metadata } from "next";
import { ConceptRadar } from "@/components/concepts/ConceptRadar";

export const metadata: Metadata = { title: "Market Radar" };

export default function Page() {
  return <ConceptRadar />;
}
