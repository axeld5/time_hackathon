import type { Metadata } from "next";

export const metadata: Metadata = { title: "Matière" };
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { MaterialView } from "@/components/views/MaterialView";
import { MATERIAL_IDS } from "@/lib/reference";

type Props = PageProps<"/approvisionnement/[materialId]">;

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
    <Suspense fallback={<Loading height={360} />}>
      <MaterialFromParams params={params} />
    </Suspense>
  );
}
