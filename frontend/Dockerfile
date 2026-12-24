FROM node:24-trixie-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM deps AS build
ENV NEXT_TELEMETRY_DISABLED=1
# Baked into the privacy page. A production build must set a real mailbox.
ARG NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL=privacy@example.com
ENV NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL=$NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL
COPY . .
# The compiler binaries (@next/swc-*) are needed for building only.
RUN npm run build && npm prune --omit=dev && rm -rf node_modules/@next/swc-*

FROM node:24-trixie-slim
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /app/.next ./.next
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/package.json /app/next.config.mjs ./
USER node
EXPOSE 3000
CMD ["node_modules/.bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
