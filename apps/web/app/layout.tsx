import type { Metadata } from "next";
import { CompleteLabProvider } from "@/components/complete-lab-provider";
import { PRODUCT } from "@/lib/product";
import "./globals.css";

export const metadata: Metadata = {
  title: `${PRODUCT.name} · ${PRODUCT.tagline}`,
  description: PRODUCT.description,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html data-scroll-behavior="smooth" lang="en">
      <body>
        <a className="skip-link" href="#main-content">Skip to content</a>
        <CompleteLabProvider>{children}</CompleteLabProvider>
      </body>
    </html>
  );
}
