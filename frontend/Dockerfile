# Node with pnpm enabled via corepack, pinned to the version in
# package.json's "packageManager" field so local and container installs
# always match (CLAUDE.md section 4: pnpm over npm, see docs/BUILD_LOG.md
# for why).
#
# Three stages:
# - dev: what docker-compose.yml runs (`target: dev`), source
#   bind-mounted, `pnpm dev` with hot reload.
# - build: compiles the production app.
# - the last stage (what Render builds by default, D20) runs it with
#   `pnpm start`.
FROM node:22-slim AS dev

RUN corepack enable

WORKDIR /app

# Dependency manifests copied first so Docker caches the install layer
# and skips it when only application code changes. pnpm-workspace.yaml
# has to be here too, it's where allowBuilds lives (pnpm 10+), without it
# pnpm blocks unrs-resolver's and sharp's postinstall scripts.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

EXPOSE 3000

CMD ["pnpm", "dev"]


FROM dev AS build

# Next.js reads its rewrites (the /api and /documents proxy to Django,
# CLAUDE.md D15) when it builds, so the backend's address has to be known
# now, not only at runtime. Render passes each service's environment
# variables in as build arguments. Never put a secret in a build
# argument: it would be baked into the image.
ARG BACKEND_INTERNAL_URL
ENV BACKEND_INTERNAL_URL=${BACKEND_INTERNAL_URL}
ENV NEXT_TELEMETRY_DISABLED=1

RUN pnpm build


FROM build AS production

ENV NODE_ENV=production

# `next start` listens on PORT, which Render sets.
CMD ["pnpm", "start"]
