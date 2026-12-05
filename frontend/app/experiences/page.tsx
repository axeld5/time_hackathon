import type { Metadata } from "next";
import { ExperimentsView } from "@/components/views/ExperimentsView";

export const metadata: Metadata = { title: "Expériences" };

export default function Page() {
  return <ExperimentsView />;
}
