FROM node:22-alpine AS frontend

WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/ /app/backend/
COPY --from=frontend /web/dist /app/frontend/dist

WORKDIR /app/backend

ARG APP_VERSION=
ENV FINANCES_STATEMENTS_DIR=/app/statements \
    FINANCES_CONFIG_DIR=/app/config \
    FINANCES_OUTPUT_DIR=/app/output \
    FINANCES_STATIC_DIR=/app/frontend/dist \
    APP_VERSION=${APP_VERSION} \
    PYTHONUNBUFFERED=1

EXPOSE 8000
USER 65534:65534
CMD ["uvicorn", "explorer.api:app", "--host", "0.0.0.0", "--port", "8000"]

# docker buildx build \
#   --platform linux/amd64,linux/arm64 \
#   --build-arg APP_VERSION=0.2.2 \
#   -t harbor.home.chaewon.io/kaiweimo/finance-statements:0.2.2 \
#   --push .
