import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TrialGuild · 自改进 Agent RAG",
  description: "自改进多专家 Agent RAG：临床试验方案生成与五维评估",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
