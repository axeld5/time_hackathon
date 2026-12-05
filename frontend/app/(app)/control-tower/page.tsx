import type { Metadata } from "next";
import { ControlTower } from "@/components/tower/ControlTower";

export const metadata: Metadata = { title: "Control Tower" };

export default function Page() {
  return <ControlTower />;
}
