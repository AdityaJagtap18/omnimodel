# Production image: build the Angular app, then serve the static output with nginx.
# The API origin is baked in at build time via src/environments/environment.production.ts
# (see angular.json's "production" configuration fileReplacements) -- not read from an env var,
# because Angular's build output is static files with no server-side process to read env vars at
# request time. Changing the API origin means changing that file and rebuilding this image.

FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build -- --configuration=production

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/frontend/browser /usr/share/nginx/html
EXPOSE 80
