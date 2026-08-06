# Space Hugging Face (SDK: Docker) — sert l'API + le front sur le port 7860
FROM node:20-alpine

WORKDIR /app

COPY package*.json ./
RUN npm ci --omit=dev

COPY src ./src
COPY public ./public

ENV NODE_ENV=production
ENV PORT=7860
EXPOSE 7860

CMD ["node", "src/server.js"]
