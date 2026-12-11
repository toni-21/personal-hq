FROM node:22-bookworm-slim AS build
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1
ARG NEXT_PUBLIC_HQ_AI_URL=""
ENV NEXT_PUBLIC_HQ_AI_URL=$NEXT_PUBLIC_HQ_AI_URL
COPY package*.json ./
RUN npm ci --no-audit --no-fund --loglevel=http
COPY . .
RUN npm run build
FROM node:22-bookworm-slim
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node:node /srv/.next/standalone ./
COPY --from=build /srv/.next/static ./.next/static
COPY --from=build /srv/public ./public
USER node
CMD ["node","server.js"]
