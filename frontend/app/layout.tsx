import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geist = Geist({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-geist-sans" });
const geistMono = Geist_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-geist-mono" });

// Set the theme while the parser is still in the head, before the page can paint.
const themeScript = `
  (() => {
    let theme;
    try { theme = localStorage.getItem("biscuitpilot-theme"); } catch {}
    if (theme !== "dark" && theme !== "light") {
      theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    document.documentElement.dataset.theme = theme;
  })();
`;

export const metadata: Metadata = {
  title: { default: "BiscuitPilot", template: "%s · BiscuitPilot" },
  description:
    "Forecast, then prescribe: raw-material procurement risk for a biscuit maker (Eurostat supply data, synthetic company data; use case inspired by the Biscuiterie de Quimper).",
};

// Browser chrome colour: a meta tag cannot read CSS variables, so it mirrors --paper and follows the OS setting.
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#fbf8f2" },
    { media: "(prefers-color-scheme: dark)", color: "#201c18" },
  ],
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geist.variable} ${geistMono.variable} h-full antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
