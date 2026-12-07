import type { Metadata } from "next";
import { Suspense } from "react";
import { PageTransition } from "@/components/motion/PageTransition";
import { SkeletonChart } from "@/components/motion/Skeleton";
import { MaterialView } from "@/components/views/MaterialView";
import { MATERIAL_IDS } from "@/lib/reference";

export const metadata: Metadata = { title: "Material" };

type Props = PageProps<"/procurement/[materialId]">;

// Prerender hint only: other material ids returned by the API are rendered on demand.
export function generateStaticParams() {
  return MATERIAL_IDS.map((materialId) => ({ materialId }));
}

async function MaterialFromParams({ params }: { params: Props["params"] }) {
  const { materialId } = await params;
  return <MaterialView materialId={materialId} />;
}

export default function Page({ params }: Props) {
  return (
    <PageTransition>
      <Suspense fallback={<SkeletonChart height={360} label="Loading the material" />}>
        <MaterialFromParams params={params} />
      </Suspense>
    </PageTransition>
  );
}
