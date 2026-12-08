import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // API_ORIGIN (server-only, e.g. https://biscuitpilot-api-production.up.railway.app) set at build time switches the
  // browser to the same-origin proxy app/api/[...path]/route.ts. Only this flag is inlined in the bundle; the
  // origin itself is read at run time by the proxy. See lib/api.ts for the other modes.
  env: {
    NEXT_PUBLIC_API_PROXY: process.env.API_ORIGIN?.trim() ? "1" : "",
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
