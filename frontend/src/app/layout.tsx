import type { Metadata, Viewport } from "next";
import { Caveat, Manrope } from "next/font/google";
import type { ReactNode } from "react";

import { siteDescription, siteName, siteUrl } from "@/shared/lib/site";

import "./globals.css";
import { AppProviders } from "./providers";

const manrope = Manrope({
  subsets: ["cyrillic", "latin"],
  variable: "--font-manrope",
  display: "swap",
});

const caveat = Caveat({
  subsets: ["cyrillic", "latin"],
  weight: "600",
  variable: "--font-caveat",
  display: "swap",
  preload: false,
});

const defaultTitle = "Тайный Санта 2027 — тайный обмен подарками онлайн";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: defaultTitle,
    template: "%s — Тайный Санта 2027",
  },
  description: siteDescription,
  applicationName: siteName,
  keywords: ["Тайный Санта", "тайный обмен подарками", "новогодний обмен подарками", "Secret Santa 2027"],
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    locale: "ru_RU",
    url: "/",
    siteName,
    title: defaultTitle,
    description: siteDescription,
    images: [
      {
        url: "/og.jpg",
        width: 1200,
        height: 630,
        alt: "Тайный Санта 2027 — новогодний обмен подарками",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: defaultTitle,
    description: siteDescription,
    images: ["/og.jpg"],
  },
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#0e0907",
  colorScheme: "dark",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru" className={`${manrope.variable} ${caveat.variable}`}>
      <body>
        <a href="#main" className="skip-link">
          К содержимому
        </a>
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
