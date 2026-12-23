FROM node:22-alpine AS build
WORKDIR /srv
COPY package*.json ./
RUN npm ci
COPY tsconfig.json ./
COPY src src
RUN npm run build && npm prune --omit=dev

FROM node:22-alpine
WORKDIR /srv
COPY --from=build /srv/package.json ./
COPY --from=build /srv/node_modules node_modules
COPY --from=build /srv/dist dist
USER node
CMD ["node", "dist/main.js"]
