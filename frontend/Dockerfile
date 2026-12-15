FROM node:22-slim

ENV NODE_ENV=production \
    PORT=8080

WORKDIR /srv
COPY package.json server.js ./
COPY public ./public
USER node

EXPOSE 8080
CMD ["node", "server.js"]
