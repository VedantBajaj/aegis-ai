import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AEGIS AI | Intelligence Workspace",
  description: "Your commerce workspace for sample order insights and local AI exploration.",
};

// Wrap the active page in one HTML document so every view inherits the same
// language, browser metadata and stylesheet without repeating the markup.
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
