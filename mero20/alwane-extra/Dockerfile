FROM alpine:latest

RUN apk add --no-cache \
    ffmpeg \
    nginx \
    dos2unix

COPY nginx.conf /etc/nginx/nginx.conf
COPY start.sh /start.sh

RUN dos2unix /start.sh && \
    chmod +x /start.sh && \
    mkdir -p /usr/share/nginx/html/hls

EXPOSE 7860

CMD ["/start.sh"]