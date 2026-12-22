# Development only. Build from frontend/ and keep Node aligned with .nvmrc.
FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530

WORKDIR /app
RUN chown node:node /app
USER node

# Keep Linux dependencies in the image, separate from source bind mounts.
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund && npm cache clean --force

COPY index.html eslint.config.js tsconfig*.json vite.config.ts vitest.config.ts ./
COPY public/ public/
COPY src/ src/

ENV ROAM_DOCKER_DEV=true
EXPOSE 5173
CMD ["./node_modules/.bin/vite", "--host", "0.0.0.0"]
