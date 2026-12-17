import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AutoCheck AI – vehicle document verification for dealers",
  description: "AI-assisted document verification, cross-checks and compliance reports for Belgian used-car dealers.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="nl">
      <body>{children}</body>
    </html>
  );
}
