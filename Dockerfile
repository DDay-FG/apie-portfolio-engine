FROM node:22-bookworm-slim AS node-runtime

FROM node-runtime AS web-deps
WORKDIR /app
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/package.json
RUN npm ci

FROM web-deps AS web-build
WORKDIR /app
COPY apps/web apps/web
RUN npm run build:web

FROM python:3.14-slim-bookworm AS api-build
ENV UV_CACHE_DIR=/tmp/uv-cache \
    UV_LINK_MODE=copy
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY apps/api apps/api
WORKDIR /app/apps/api
RUN uv sync --frozen

FROM python:3.14-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/apps/api/.venv/bin:/usr/local/bin:$PATH" \
    PORT=3000 \
    API_PORT=8000 \
    INTERNAL_API_BASE_URL=http://127.0.0.1:8000 \
    HOSTNAME=0.0.0.0
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash \
    && rm -rf /var/lib/apt/lists/* \
    && addgroup --system --gid 1001 apie \
    && adduser --system --uid 1001 --ingroup apie apie
COPY --from=node-runtime /usr/local/ /usr/local/
COPY --from=api-build --chown=apie:apie /app/apps/api /app/apps/api
COPY --from=web-build --chown=apie:apie /app/apps/web/.next/standalone /app
COPY --from=web-build --chown=apie:apie /app/apps/web/.next/static /app/apps/web/.next/static
COPY --chown=apie:apie --chmod=755 docker/start-demo.sh /app/docker/start-demo.sh
USER apie
EXPOSE 3000 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health').read()"
CMD ["/app/docker/start-demo.sh"]
