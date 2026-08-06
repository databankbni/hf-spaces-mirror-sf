
# 1. Base Image: Lightweight Node.js environment
FROM node:20-slim

# Install git in case it's needed, though not strictly required if copying files
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 2. Clone your repository directly into the container
# (Alternatively, if this Dockerfile lives inside your Hugging Face Space repo, use: COPY . .)
RUN git clone https://github.com/afsalknassar/nuvio-animation-addon.git .

# 3. Install production dependencies
RUN npm install --production

# --- ENVIRONMENT VARIABLES ---
# Hugging Face Spaces require the application to run on port 7860
ENV PORT=7860
ENV NODE_ENV=production

# Paste your actual TMDB key here as a fallback, 
# though it's safer to set this inside the Hugging Face Space "Repository Secrets" settings!
ENV TMDB_API_KEY="9cc4c06822e95c201ce0ff3a0fbb20f6"

# 4. Expose the Hugging Face standard port
EXPOSE 7860

# 5. Start the addon
CMD ["node", "addon.js"]
