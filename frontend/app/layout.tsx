import type { Metadata } from "next";
import { Alef, Azeret_Mono, Suez_One } from "next/font/google";
import "./globals.css";

// Three roles, three faces. Suez One is a heavy Hebrew display type — it carries the
// wordmark and every price, which are the only things on this page that shout. Alef is a
// sturdy Hebrew text face with just two weights, and that limit keeps the body honest.
// Azeret Mono is for figures that want to line up: barcodes, unit prices, counts.
// next/font self-hosts all three at build time, so the static export makes no third-party
// request and there is no swap flash.
const display = Suez_One({
  subsets: ["hebrew", "latin"],
  weight: "400",
  variable: "--font-display",
  display: "swap",
});

const body = Alef({
  subsets: ["hebrew", "latin"],
  weight: ["400", "700"],
  variable: "--font-body",
  display: "swap",
});

const mono = Azeret_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "סל־קל — כמה זה עולה באמת",
  description:
    "השוואת מחירי סופרמרקטים בפתח תקווה. מחפשים מוצר או בונים סל, ורואים איפה הוא יוצא הכי זול.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="he"
      dir="rtl"
      className={`${display.variable} ${body.variable} ${mono.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-paper text-ink font-body">{children}</body>
    </html>
  );
}
