# Client (React + Vite). Build kontekst je koren repozitorijuma (vidi docker-compose.yml).
# 1) build staticke aplikacije
FROM node:22-alpine AS build
WORKDIR /app

COPY client/package.json client/package-lock.json ./
RUN npm ci

# VITE_* se ugradjuju u aplikaciju pri build-u (adresa engine-a kako je vidi pregledac).
ARG VITE_API_URL=http://localhost:5000
ARG VITE_WS_URL=
ARG VITE_WS_ENABLED=false
ENV VITE_API_URL=$VITE_API_URL \
    VITE_WS_URL=$VITE_WS_URL \
    VITE_WS_ENABLED=$VITE_WS_ENABLED

COPY client/ .
RUN npm run build

# 2) posluzivanje preko nginx-a
FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
