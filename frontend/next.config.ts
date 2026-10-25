import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Django URLs use trailing slashes; do not 308-strip them before the App Router proxy.
  skipTrailingSlashRedirect: true,
};

export default nextConfig;
