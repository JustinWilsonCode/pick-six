import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // web/Dockerfile asks for a self-contained server; `npm start` needs the normal build
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  // Tailwind CSS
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
