import path from "node:path";
import { fileURLToPath } from "node:url";
import type { NextConfig } from "next";

// A stray lockfile higher up the developer's home directory makes Next infer the
// wrong workspace root. Pin it to this folder. `__dirname` is defined when Next
// loads the config as CJS; the import.meta fallback covers the ESM path so this
// can never break a build on a host that resolves it differently.
const projectRoot =
  typeof __dirname !== "undefined"
    ? __dirname
    : path.dirname(fileURLToPath(import.meta.url));

const nextConfig: NextConfig = {
  turbopack: { root: path.resolve(projectRoot) },
};

export default nextConfig;
