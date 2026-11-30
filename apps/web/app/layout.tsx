import Providers from "@/components/Providers";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "Carbon Atlas — European Building Stock",
  description:
    "Mapping the environmental future of Europe's built environment.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
