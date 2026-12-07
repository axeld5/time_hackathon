// Full-bleed pages (landing, walkthrough): no app header or footer; each page brings its own bar.
export default function LandingLayout({ children }: LayoutProps<"/">) {
  return <>{children}</>;
}
