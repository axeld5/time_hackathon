# syntax=docker/dockerfile:1
# BiscuitPilot UI (Next.js, `next start`). Build from the repo root:
#   docker build -f docker/frontend.Dockerfile --build-arg API_ORIGIN=http://backend:8000 .
# The browser calls the UI's own /api, which the Next server proxies to API_ORIGIN (frontend/app/api/).
# API_ORIGIN at build time switches the bundle to the proxy; at run time it says where the API is, so the
# same image can point at another API. NEXT_PUBLIC_API_URL (browser calls the API directly, CORS) and
# NEXT_PUBLIC_USE_MOCKS=1 (no API) still work.

FROM node:22-slim AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend/ ./
ARG API_ORIGIN=
ARG NEXT_PUBLIC_API_URL=
ARG NEXT_PUBLIC_USE_MOCKS=
ENV API_ORIGIN=$API_ORIGIN \
    NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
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
