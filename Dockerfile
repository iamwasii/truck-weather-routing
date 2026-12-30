FROM node:26-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app/backend

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --no-create-home --shell /usr/sbin/nologin app

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/manage.py ./
COPY backend/config ./config
COPY backend/trips ./trips
COPY --from=frontend /frontend/dist /app/frontend/dist
RUN python -m whitenoise.compress --quiet /app/frontend/dist

USER app
EXPOSE 8000

# One worker: the forecast cache and rate limits live in its memory. Requests
# mostly wait on other services, so threads are enough to serve many at once.
# Forwarding headers are trusted only from the compose network, which is where
# the host web server appears to come from.
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "16", \
     "--timeout", "60", "--worker-tmp-dir", "/dev/shm", "--forwarded-allow-ips", "10.231.24.0/24"]
