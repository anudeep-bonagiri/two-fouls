export const metadata = { title: "Two Fouls", description: "Sit or play your starter with two fouls, in points." };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, fontFamily: "system-ui, sans-serif", background: "#f7f6f2", color: "#1c1c1c" }}>{children}</body>
    </html>
  );
}
