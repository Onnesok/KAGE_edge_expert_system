import type { Metadata, Viewport } from "next";
import { Roboto } from "next/font/google";
import "./globals.css";
import { themeInitScript } from "@/lib/theme";

const roboto = Roboto({
  subsets: ["latin"],
  weight: ["300", "400", "500", "700"],
  variable: "--font-roboto",
  display: "swap",
});

export const metadata: Metadata = {
  title: "KAGE — Knowledge-Guided Agentic Governance Engine",
  description:
    "Edge-first agentic eldercare platform with governed routing, ELSA sensors, and caregiver transparency.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 5,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#0E0C15" },
  ],
  colorScheme: "light dark",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${roboto.variable} h-full`} suppressHydrationWarning>
      <head>
        {/* Inline before paint — avoid next/script (React 19 warns on client script tags). */}
        <script
          id="kage-theme-init"
          dangerouslySetInnerHTML={{ __html: themeInitScript }}
        />
      </head>
      <body className="min-h-full bg-white font-sans text-n-8 antialiased dark:bg-n-8 dark:text-n-1">
        {children}
      </body>
    </html>
  );
}
