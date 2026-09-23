# Node with pnpm enabled via corepack, pinned to the version in
# package.json's "packageManager" field so local and container installs
# always match (CLAUDE.md section 4: pnpm over npm, see docs/BUILD_LOG.md
# for why).
FROM node:22-slim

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
