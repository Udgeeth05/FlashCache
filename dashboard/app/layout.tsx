
import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "FlashCache | Distributed Cache Dashboard",
  description: "Monitor and manage your FlashCache cluster.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
