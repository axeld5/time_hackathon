import type { Metadata } from "next";
import { ConceptInbox } from "@/components/concepts/ConceptInbox";

export const metadata: Metadata = { title: "Decision Inbox" };

export default function Page() {
  return <ConceptInbox />;
}
