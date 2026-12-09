FROM node:24.22.1-bookworm-slim AS build

WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

FROM nginx:1.30-alpine

ENV NGINX_ENVSUBST_FILTER=^PDF_REQUEST_MAX_BYTES$
COPY --chmod=755 frontend/nginx/15-pdf-request-limit.envsh /docker-entrypoint.d/
COPY frontend/nginx/default.conf.template /etc/nginx/templates/
COPY --from=build /app/dist /usr/share/nginx/html
