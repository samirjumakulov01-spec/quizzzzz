# Stage 1: build the React app. Stage 2: Nginx serves it and proxies /api, /ws,
# /static and the Django admin to the backend container.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY . .
# Same-origin deployment: API at /api and WebSockets at /ws on the same domain.
ENV VITE_API_URL="" VITE_WS_URL=""
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
ENV DJANGO_ADMIN_URL=django-admin/ BACKEND_UPSTREAM=backend:8000
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -q -O /dev/null http://127.0.0.1/healthz || exit 1
