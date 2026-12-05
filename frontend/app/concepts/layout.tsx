import type { Metadata } from "next";
import { ConceptBar } from "@/components/concepts/ConceptBar";

export const metadata: Metadata = { title: { default: "UI concepts", template: "%s · UI concepts · BiscuitPilot" } };

export default function ConceptsLayout({ children }: LayoutProps<"/concepts">) {
  return (
    <>
      <ConceptBar />
      <div className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 sm:px-6">{children}</div>
    </>
  );
}
