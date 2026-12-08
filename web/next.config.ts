import type { NextConfig } from "next";

// 后端地址：开发时由 API_BASE 覆盖，默认本地 8000
const API_BASE = process.env.API_BASE || "http://127.0.0.1:8000";
// 经 DSH webserver(3080) 反代透出时挂 /medagent 前缀；独立部署留空
const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";

const nextConfig: NextConfig = {
  basePath,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_BASE}/api/:path*` }];
  },
};

export default nextConfig;
