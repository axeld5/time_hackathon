import { ViewTransition, type ReactNode } from "react";

/**
 * Route transition: the old page fades out fast, the new one rises in (globals.css, `.page-enter` /
 * `.page-exit`). Next.js <Link> navigations are React transitions, so they animate; browser back/forward do
 * not. Put it in each page.tsx, not in a layout: layouts persist, so enter and exit never fire there.
 */
export function PageTransition({ children }: { children: ReactNode }) {
  return (
    <ViewTransition enter="page-enter" exit="page-exit" default="none">
      {children}
    </ViewTransition>
  );
}
