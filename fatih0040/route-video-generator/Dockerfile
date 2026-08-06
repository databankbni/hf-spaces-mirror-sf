# Node.js tabanlı resmi imajı kullanıyoruz
FROM node:18

# Sistem güncellemelerini yapıp hem FFmpeg hem de Chrome için gereken tüm bağımlılıkları kuruyoruz
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxext6 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    --no-install-recommends && \
    rm -rf /var/lib/apt/lists/*

# Çalışma dizinini belirliyoruz
WORKDIR /app

# Bağımlılıkları kopyalayıp yüklüyoruz
COPY package*.json ./
RUN npm install

# Tüm proje dosyalarını içeri alıyoruz
COPY . .

# Hugging Face Spaces varsayılan olarak 7860 portunu dinler
EXPOSE 7860

# Uygulamayı ayağa kaldırıyoruz
CMD [ "node", "index.js" ]