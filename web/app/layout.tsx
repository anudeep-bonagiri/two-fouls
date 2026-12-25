import "@fontsource-variable/doto/full.css";
import "@fontsource/barlow-semi-condensed/500.css";
import "@fontsource/barlow-semi-condensed/800.css";
import "./globals.css";

export const metadata = { title: "Two Fouls", description: "Coaches bench two-foul starters by the half, not by the player. Here is what the data can and cannot say about it." };
export const viewport = { themeColor: "#F2591C" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
