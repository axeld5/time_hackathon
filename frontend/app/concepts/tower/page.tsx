import type { Metadata } from "next";
import { ConceptTower } from "@/components/concepts/ConceptTower";

export const metadata: Metadata = { title: "Control Tower" };

export default function Page() {
  return <ConceptTower />;
}
