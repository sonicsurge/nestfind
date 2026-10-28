import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Django URLs use trailing slashes; do not 308-strip them before the App Router proxy.
  skipTrailingSlashRedirect: true,
  async headers() {
    return [
      {
        source: "/brief-share/:token*",
        headers: [
          { key: "Cache-Control", value: "no-store" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
      {
        source: "/password-reset/confirm",
        headers: [
          { key: "Cache-Control", value: "no-store" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
    ];
  },
};

export default nextConfig;
