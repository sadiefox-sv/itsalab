FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .

# Vite env vars are compile-time, so they have to be passed as build args,
# not left as regular container env vars (those wouldn't take effect —
# the JS is already built by the time the container runs).
#
# Note: there's no API key build arg anymore. Auth is now handled via
# the login screen (session token issued after checking your Actual
# password), so nothing sensitive needs to be baked into the JS bundle.
ARG VITE_API_BASE_URL
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
