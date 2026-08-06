FROM node:20-slim
RUN apt-get update && apt-get install -y chromium fonts-liberation fonts-noto-cjk libgtk-3-0 libnss3 libxss1 libasound2 libgbm1 libxshmfence1 --no-install-recommends && rm -rf /var/lib/apt/lists/*
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
ENV PUPPETEER_SKIP_CHROMIUM_DOWNLOAD=true
ENV MARP_USER=root
ENV NODE_ENV=production
WORKDIR /app
COPY package.json ./
RUN npm install --production
COPY . .
RUN mkdir -p /tmp/marp
EXPOSE 7860
CMD ["node", "server.js"]
