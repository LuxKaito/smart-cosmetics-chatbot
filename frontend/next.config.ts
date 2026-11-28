import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Bản dựng tự đủ trong .next/standalone (server.js + đúng các file cần chạy): image Docker không phải chép node_modules.
  output: "standalone",
  agentRules: false,
};

export default nextConfig;
