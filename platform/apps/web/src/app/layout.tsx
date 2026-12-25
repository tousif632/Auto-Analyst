import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Auto Analyst — Zero-Trust Business Intelligence & Sales RAG",
  description: "Unified sales intelligence and zero-trust AI analytics for online/offline stores and tech teams.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
