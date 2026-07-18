import type { Metadata } from "next";
import { Inter, Manrope } from "next/font/google";
import { LabProvider } from "@/components/lab-provider";
import { PRODUCT } from "@/lib/product";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-body" });
const manrope = Manrope({ subsets: ["latin"], variable: "--font-display" });

export const metadata: Metadata = {
  title: `${PRODUCT.name} · ${PRODUCT.tagline}`,
  description: PRODUCT.description,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html data-scroll-behavior="smooth" lang="en">
      <body className={`${inter.variable} ${manrope.variable}`}>
        <a className="skip-link" href="#main-content">Skip to content</a>
        <LabProvider>{children}</LabProvider>
      </body>
    </html>
  );
}
