import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DEUS — QR и Telegram-оповещения",
  description: "Подключитесь к оповещениям вашей точки DEUS через Telegram.",
  icons: {
    icon: "/favicon.svg",
    shortcut: "/favicon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ru">
      <body className="antialiased">{children}</body>
    </html>
  );
}
