import type { Metadata } from "next";
import { Suspense } from "react";
import { PageTransition } from "@/components/motion/PageTransition";
import { StoryPlayer } from "@/components/story/StoryPlayer";

export const metadata: Metadata = { title: "How it works" };

export default function Page() {
  return (
    <PageTransition>
      {/* The player reads ?scene, ?autoplay and ?at from the URL: a Suspense boundary keeps the shell static. */}
      <Suspense>
        <StoryPlayer />
      </Suspense>
    </PageTransition>
  );
}
