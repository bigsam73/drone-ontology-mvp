import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Drone Ontology Dashboard",
  description: "Spatial ontology management for drone operations",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="h-full">
      <head>
        <link
          href="https://unpkg.com/maplibre-gl@4.7.0/dist/maplibre-gl.css"
          rel="stylesheet"
        />
      </head>
      <body className="h-full">{children}</body>
    </html>
  );
}
