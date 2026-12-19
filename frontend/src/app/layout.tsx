import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "AI Video Studio — LatentSync 1.5",
  description:
    "Không gian thử nghiệm video và khẩu hình tiếng Việt, self-hosted.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <body>{children}</body>
    </html>
  );
}
