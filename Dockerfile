FROM node:24-bookworm-slim AS node
FROM python:3.13-slim-bookworm

# Node's shared libraries must also be present in the Python base image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && node --version \
    && npm --version

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    REFLEX_USE_NPM=1 \
    REFLEX_USE_GRANIAN=false \
    REFLEX_TELEMETRY_ENABLED=false \
    BLOOMCART_BACKEND=firebase

COPY requirements.txt pyproject.toml uv.lock rxconfig.py ./
RUN pip install --no-cache-dir -r requirements.txt
COPY reflex.lock/ ./reflex.lock/
COPY bloomcart/ ./bloomcart/
COPY assets/ ./assets/
COPY scripts/render_build.py scripts/start_render.py ./scripts/

# Public client configuration only. Never add a private key or session as ARG.
ARG FIREBASE_PROJECT_ID
ARG FIREBASE_API_KEY
ARG FIREBASE_AUTH_DOMAIN
ARG RENDER_EXTERNAL_URL
ARG BLOOMCART_PUBLIC_URL
RUN python scripts/render_build.py

EXPOSE 10000
CMD ["python", "scripts/start_render.py"]
