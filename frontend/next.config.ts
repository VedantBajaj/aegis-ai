import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Docker copies the standalone server and its runtime dependencies into the final image.
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  // Process the global stylesheet through Tailwind when Next.js builds the dashboard.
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
