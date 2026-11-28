# Image của giao diện Next.js, dựng ở chế độ `output: "standalone"` (next.config.ts): image cuối chỉ chứa server.js
# và các file nó cần, không kèm node_modules đầy đủ.
# Dựng từ thư mục frontend/:  docker build -t cosmetics/chatbot-web:local frontend

FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS builder
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
# HOSTNAME=0.0.0.0: server.js nghe trên mọi địa chỉ của container để cổng 3000 mở ra ngoài được.
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
COPY --from=builder --chown=node:node /app/public ./public
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
