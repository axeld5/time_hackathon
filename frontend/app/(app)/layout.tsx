import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";

export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <>
      <a href="#content" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-paper focus:px-3 focus:py-2">
        Skip to content
      </a>
      <SiteHeader />
      <main id="content" className="mx-auto w-full max-w-[1440px] flex-1 px-8 py-10 sm:px-10">
        {children}
      </main>
      <SiteFooter />
    </>
  );
}
