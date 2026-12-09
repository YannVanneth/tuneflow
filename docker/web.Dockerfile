# TuneFlow web image (Next.js standalone). Build from the repo root:
#   docker build -f docker/web.Dockerfile -t tuneflow-web .
# The /api/* proxy target is fixed at build time to the compose service http://api:8000
# (apps/web/next.config.ts), so the image needs no environment variables at runtime.
# Bun installs and builds; the standalone server.js runs on Node (Next's supported runtime).
FROM oven/bun:1.4 AS deps
WORKDIR /app
COPY apps/web/package.json apps/web/bun.lock ./
RUN --mount=type=cache,target=/root/.bun/install/cache bun install --frozen-lockfile

FROM oven/bun:1.4 AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY apps/web ./
RUN bun run build

FROM node:22-slim AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
