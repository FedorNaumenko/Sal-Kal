import type { NextConfig } from "next";
import path from "node:path";
import { fileURLToPath } from "node:url";

// GitHub Pages serves a project site from /<repo>, so every asset and the data fetch need
// that prefix. It has to be known at build time (Next inlines it into the client bundle),
// hence an env var the deploy workflow sets rather than a runtime lookup. Empty in dev.
const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

const nextConfig: NextConfig = {
  // Static HTML/JS export to out/ — there is no server in the deployed system.
  output: "export",
  basePath,
  assetPrefix: basePath,

  // Pin the workspace root — a stray package-lock.json in the user's home dir
  // otherwise gets picked as the root and Turbopack warns on every build.
  turbopack: { root: path.dirname(fileURLToPath(import.meta.url)) },
};

export default nextConfig;
