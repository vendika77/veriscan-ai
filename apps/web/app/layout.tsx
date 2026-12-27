import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VeriScan AI — Pemeriksaan gambar lokal",
  description: "Periksa bukti digital tanpa mengunggah ke layanan pihak ketiga.",
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="id"><body>{children}</body></html>;
}
