FROM node:22-slim

WORKDIR /app

COPY package*.json ./

RUN npm install

COPY . .

RUN npm run build

RUN npm prune --production

EXPOSE 7860

ENV PORT=7860
ENV HOST=0.0.0.0

CMD ["node", "dist/index.js"]
