# ---- Frontend build (Vite/React) -------------------------------------------
FROM node:26-alpine AS frontend

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- Runtime (Flask API + built SPA) ---------------------------------------
FROM python:3.13-alpine

RUN echo "os-refresh 2026-12-10" && apk upgrade --no-cache

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=5000 \
    FRONTEND_DIST=/app/frontend/dist

RUN addgroup -g 10001 app && adduser -D -u 10001 -G app app

COPY requirements.txt ./
RUN apk add --no-cache --virtual .build-deps gcc musl-dev python3-dev libffi-dev \
    && pip install --no-cache-dir -r requirements.txt \
    && apk del .build-deps

COPY backend/ ./backend/
COPY --from=frontend /app/frontend/dist ./frontend/dist

RUN mkdir -p /app/backend/instance && chown -R app:app /app

USER app

EXPOSE 5000

CMD ["sh", "-c", "cd /app/backend && exec gunicorn -b 0.0.0.0:${PORT} -w 2 --threads 2 --timeout 120 app:app"]
