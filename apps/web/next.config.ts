import { fileURLToPath } from "node:url";
import type { NextConfig } from "next";

// The browser only talks to this server; /api/* is proxied to FastAPI on the same origin. API_INTERNAL_URL is an
// optional dev/test override of the fixed default (the compose service name). No .env file: see CLAUDE.md.
const api = process.env.API_INTERNAL_URL ?? "http://api:8000";

const config: NextConfig = {
  output: "standalone",
  // Trace files from this app's folder, not from a stray lockfile higher up (keeps .next/standalone/server.js flat).
  outputFileTracingRoot: fileURLToPath(new URL(".", import.meta.url)),
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default config;
