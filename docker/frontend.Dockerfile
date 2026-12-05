# syntax=docker/dockerfile:1
# BiscuitPilot UI (Next.js, `next start`). Build from the repo root:
#   docker build -f docker/frontend.Dockerfile --build-arg NEXT_PUBLIC_API_URL=https://api.example.com .
# NEXT_PUBLIC_* values are baked in at build time: the API URL must be reachable from the user's browser.
# Kept outside frontend/ (owned by the frontend team) and needs no change to their config.

FROM node:22-slim AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend/ ./
ARG NEXT_PUBLIC_API_URL=
ARG NEXT_PUBLIC_USE_MOCKS=
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
    NEXT_PUBLIC_USE_MOCKS=$NEXT_PUBLIC_USE_MOCKS \
    NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node /app /app
USER node
EXPOSE 3000
CMD ["npx", "next", "start", "-p", "3000"]
