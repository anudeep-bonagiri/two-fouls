import "@fontsource-variable/doto/full.css";
import "@fontsource/barlow-semi-condensed/500.css";
import "@fontsource/barlow-semi-condensed/800.css";
import "./globals.css";
import { TAGLINE } from "./tagline";

export const metadata = { metadataBase: new URL("https://anudeepb.tech"), title: "Two Fouls", description: TAGLINE };
export const viewport = { themeColor: "#F2591C" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
