import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "BiscuitPilot", template: "%s · BiscuitPilot" },
  description:
    "Forecast, then prescribe: raw-material procurement for a biscuit maker (Eurostat supply data, synthetic company data; use case inspired by the Biscuiterie de Quimper).",
};

export const viewport: Viewport = {
  themeColor: "#0d2340",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
