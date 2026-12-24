import "@fontsource-variable/doto/full.css";
import "@fontsource/barlow/400.css";
import "@fontsource/barlow/600.css";
import "./globals.css";

export const metadata = { title: "Two Fouls", description: "Sit or play your starter with two fouls, in points." };
export const viewport = { themeColor: "#16201C" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
