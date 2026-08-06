FROM node:22-slim

ENV NODE_ENV=production
ENV PORT=7860
ENV DATA_DIR=/home/node/data

WORKDIR /app

COPY package.json ./
COPY server.js ./
COPY public ./public

RUN mkdir -p /home/node/data && chown -R node:node /app /home/node/data
USER node

EXPOSE 7860

CMD ["node", "server.js"]
