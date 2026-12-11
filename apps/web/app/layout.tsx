import { Geist, Geist_Mono } from "next/font/google";
import "./style.css";
import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { PwaRegister } from "./pwa";

const geist = Geist({
  subsets: ["latin"],
  variable: "--font-geist",
  display: "swap",
});

const mono = Geist_Mono({
  subsets: ["latin"],
  variable: "--font-geist-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Personal HQ",
  description: "Your private workspace",
  applicationName: "Personal HQ",
  manifest: "/manifest.webmanifest",
  appleWebApp: {
    capable: true,
    title: "Personal HQ",
    statusBarStyle: "default",
  },
  icons: {
    icon: "/icons/icon-192.png",
    apple: "/icons/icon-192.png",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#131824",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-GB" className={`${geist.variable} ${mono.variable}`}>
      <body>
        {children}
        <PwaRegister />
      </body>
    </html>
  );
}
