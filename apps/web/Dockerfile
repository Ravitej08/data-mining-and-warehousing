FROM node:24-alpine

WORKDIR /workspace

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/api/package.json apps/api/package.json
COPY apps/web/package.json apps/web/package.json

RUN corepack enable && corepack prepare pnpm@11.5.2 --activate \
    && pnpm install --frozen-lockfile

COPY apps/web apps/web

WORKDIR /workspace/apps/web

EXPOSE 3000

CMD ["pnpm", "dev", "--host", "0.0.0.0", "--port", "3000"]
