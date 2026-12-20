import type { NextConfig } from "next";
const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  experimental: {
    // Rewrites otherwise stop after 30s, aborting uploads and media validation.
    proxyTimeout: 600_000,
    // Next clones rewrite bodies too. Its 10 MiB default truncates large MOVs
    // while preserving Content-Length, leaving the API waiting for missing data.
    // Match the API's 250 MiB file limit plus multipart overhead.
    proxyClientMaxBodySize: "251mb",
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_INTERNAL_URL || "http://127.0.0.1:8000"}/api/:path*`,
      },
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};
export default config;
