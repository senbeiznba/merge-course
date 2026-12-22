import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // DEP-03: самодостаточная сборка для образа Docker
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
};

export default nextConfig;
