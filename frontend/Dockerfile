# syntax=docker/dockerfile:1
#   docker build --target runtime ./frontend

FROM node:24-alpine AS base
ENV PNPM_HOME=/pnpm \
    PATH=/pnpm:$PATH \
    COREPACK_ENABLE_DOWNLOAD_PROMPT=0
# The pnpm version is the one pinned in package.json ("packageManager").
RUN corepack enable
WORKDIR /app

# ---- dependencies only: cached until the manifest or the lockfile change ----
FROM base AS deps
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
# The workspace's packages: their manifests are part of what the lockfile describes.
COPY ui/package.json ui/
RUN --mount=type=cache,id=pnpm-store,target=/pnpm/store pnpm install --frozen-lockfile

# ---- dev: Vite with hot reload; source is bind-mounted by docker compose ----
FROM deps AS dev
COPY . .
EXPOSE 5173
CMD ["pnpm", "dev"]

# ---- build: static files ----
FROM deps AS build
# Identifies the build; used to bust caches of translation files.
ARG BUILD_ID=local
ENV VITE_BUILD_ID=$BUILD_ID
# The name of the product, as the interface shows it (APP_NAME of the installation).
ARG APP_NAME=EasyMusic
ENV VITE_APP_NAME=$APP_NAME
COPY . .
RUN pnpm build

# ---- runtime: nginx serving the static build as a non-root user ----
FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
# Where errors of the browser are reported, told at start, not built in (docs/monitoring.md).
COPY --chmod=0755 runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]

# ---- storybook: the component library of the UI kit, as static pages ----
# Served to developers at dev.<domain>/storybook/ (docker-compose.hosts.yml).
FROM deps AS storybook-build
COPY . .
RUN pnpm -C ui build-storybook --output-dir /storybook

FROM nginxinc/nginx-unprivileged:1.29-alpine AS storybook
COPY storybook.nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=storybook-build /storybook /usr/share/nginx/html/storybook
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
