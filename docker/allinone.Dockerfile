# TuneFlow all-in-one image: the whole stack in one container. Build from the repo root:
#   docker build -f docker/allinone.Dockerfile -t tuneflow/tuneflow .
# Run:
#   docker run -p 3000:3000 -v tuneflow-data:/data tuneflow/tuneflow
#
# s6-overlay v3 supervises postgres 17, redis, the api, the arq worker, the web app and a
# cloudflared quick tunnel. Postgres keeps its data in /data/pg, so the one /data volume
# holds the database and instance.key together. At start, /etc/hosts maps db, redis, api
# and tunnel to 127.0.0.1, so the app's fixed defaults work unchanged: no env vars needed.

ARG S6_OVERLAY_VERSION=3.2.3.2

# --- web: same build as docker/web.Dockerfile (the /api proxy target is http://api:8000)
FROM oven/bun:1.4 AS web-deps
WORKDIR /app
COPY apps/web/package.json apps/web/bun.lock ./
RUN --mount=type=cache,target=/root/.bun/install/cache bun install --frozen-lockfile

FROM oven/bun:1.4 AS web-build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=web-deps /app/node_modules ./node_modules
COPY apps/web ./
RUN bun run build

FROM node:22-slim AS node

FROM cloudflare/cloudflared:latest AS cloudflared

# --- runtime
FROM python:3.12-slim
ARG S6_OVERLAY_VERSION
ARG TARGETARCH

# Debian 13 ships PostgreSQL 17.
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-17 redis-server xz-utils ca-certificates curl \
 && rm -rf /var/lib/apt/lists/* \
 && rm -rf /var/lib/postgresql/17/main /etc/postgresql \
 && useradd --system --create-home --home-dir /home/tuneflow tuneflow

RUN set -eu; \
    case "${TARGETARCH:-amd64}" in amd64) arch=x86_64 ;; arm64) arch=aarch64 ;; *) echo "unsupported arch" >&2; exit 1 ;; esac; \
    base="https://github.com/just-containers/s6-overlay/releases/download/v${S6_OVERLAY_VERSION}"; \
    for f in s6-overlay-noarch.tar.xz "s6-overlay-${arch}.tar.xz"; do \
      curl -fsSL "$base/$f" -o "/tmp/$f"; \
      curl -fsSL "$base/$f.sha256" | sed "s#  .*#  /tmp/$f#" | sha256sum -c -; \
      tar -C / -Jxpf "/tmp/$f"; rm "/tmp/$f"; \
    done

COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=cloudflared /usr/local/bin/cloudflared /usr/local/bin/cloudflared
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:/usr/lib/postgresql/17/bin:$PATH" \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000 \
    S6_KEEP_ENV=1 \
    S6_BEHAVIOUR_IF_STAGE2_FAILS=2 \
    S6_CMD_WAIT_FOR_SERVICES_MAXTIME=0 \
    S6_SERVICES_GRACETIME=8000

# --- api + worker (same steps as docker/api.Dockerfile)
WORKDIR /app/api
COPY apps/api/pyproject.toml apps/api/uv.lock apps/api/README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project
COPY apps/api/src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

# --- web (Next.js standalone server)
WORKDIR /app/web
COPY --from=web-build /app/.next/standalone ./
COPY --from=web-build /app/.next/static ./.next/static
COPY --from=web-build /app/public ./public

# --- s6 services: cont-init, postgres, redis, api, worker, web, tunnel
COPY docker/s6/s6-rc.d /etc/s6-overlay/s6-rc.d
COPY docker/s6/user-bundles.d /etc/s6-overlay/user-bundles.d
COPY docker/s6/scripts /etc/s6-overlay/scripts

RUN mkdir -p /data
VOLUME /data
EXPOSE 3000
ENTRYPOINT ["/init"]
