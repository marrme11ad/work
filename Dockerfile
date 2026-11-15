# One container for the whole website: FastAPI serves the API under /api and the built React app for every other path.
#
#   docker build -t supply-chain-ai .
#   docker run -p 8000:8000 -v scm-data:/data -e PUBLIC_URL=http://localhost:8000 supply-chain-ai
#
# All customer data lives in /data (SQLite files). Mount a persistent disk or volume there, or it is lost on every
# restart. Run one container with one worker: the background jobs run inside the server process, and SQLite expects
# a single server writing to it. README.md ("Running in Docker") lists the settings and secrets to give it.

# ---------------------------------------------------------------- 1. build the website's pages
FROM node:26-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build:web

# ---------------------------------------------------------------- 2. the server
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SCM_DATA_DIR=/data \
    PORT=8000

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --require-hashes -r requirements.txt

COPY backend/app ./app
COPY backend/site_config.json ./
COPY --from=frontend /src/frontend/dist /app/frontend/dist

# The server runs as an ordinary user that can write only to the data folder.
RUN useradd --uid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin app \
    && mkdir -p /data && chown app:app /data && chmod 700 /data
USER app
VOLUME ["/data"]
EXPOSE 8000

# PORT is set by most hosting providers. --proxy-headers only trusts the addresses in FORWARDED_ALLOW_IPS
# (uvicorn's default is 127.0.0.1); set it to the host's proxy addresses so rate limits see real visitors.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --workers 1 --proxy-headers"]
