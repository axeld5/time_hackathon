import type { Metadata } from "next";
import { ControlTower } from "@/components/tower/ControlTower";
import { PageTransition } from "@/components/motion/PageTransition";

export const metadata: Metadata = { title: "Control Tower" };

export default function Page() {
  return (
    <PageTransition>
      <ControlTower />
    </PageTransition>
  );
}
