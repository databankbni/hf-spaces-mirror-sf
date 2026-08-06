FROM node:20-alpine
ENV CACHE_BUST=1783784397
ARG BUILD_ID=1783764915
RUN echo "build_id=" > /tmp/.build_id
WORKDIR /app/saas-slim
COPY saas-slim/package.json saas-slim/package-lock.json ./
RUN npm ci --production=false
COPY saas-slim/ .
RUN npm run build
ENV PORT=3000
ENV HOSTNAME=0.0.0.0
ENV NEXT_TELEMETRY_DISABLED=1
EXPOSE 3000
CMD ["npm", "start"]
