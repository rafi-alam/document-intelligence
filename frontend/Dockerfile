FROM node:24-bookworm-slim AS dependencies
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /srv/frontend
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund


FROM dependencies AS source
COPY . .


# Code style, types and tests. Not part of the app: see "web-checks" in docker-compose.override.yml.
FROM source AS checks
CMD ["npm", "run", "check"]


FROM source AS build
# Where the browser of the person finds the API. It becomes part of the pages.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build


FROM node:24-bookworm-slim AS production
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /srv/frontend
COPY --from=build /srv/frontend/.next/standalone ./
COPY --from=build /srv/frontend/.next/static .next/static
COPY --from=build /srv/frontend/public public
USER node
CMD ["node", "server.js"]
