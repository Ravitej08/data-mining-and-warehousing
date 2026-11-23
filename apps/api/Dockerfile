FROM node:24-alpine

WORKDIR /workspace

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/api/package.json apps/api/package.json
COPY apps/web/package.json apps/web/package.json

RUN corepack enable && corepack prepare pnpm@11.5.2 --activate \
    && pnpm install --frozen-lockfile

COPY apps/api apps/api

WORKDIR /workspace/apps/api

EXPOSE 4000

CMD ["pnpm", "dev"]
