FROM node:22-alpine AS build

WORKDIR /app

RUN corepack enable

COPY frontend/package.json ./
RUN pnpm install --no-frozen-lockfile

COPY frontend /app

ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN pnpm run build

FROM nginx:1.27-alpine

COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
