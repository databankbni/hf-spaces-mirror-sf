# استخدام نسخة أكثر استقراراً
FROM alpine:3.18

# دمج أوامر التثبيت في طبقة واحدة لتقليل حجم الصورة
RUN apk add --no-cache \
    ffmpeg \
    nginx \
    nginx-mod-rtmp \
    dos2unix

# إعداد مجلدات العمل
WORKDIR /app

# نسخ ملفات الإعداد
COPY nginx.conf /etc/nginx/nginx.conf
COPY start.sh /start.sh

# إعداد الصلاحيات في أمر واحد
RUN dos2unix /start.sh && \
    chmod +x /start.sh && \
    mkdir -p /usr/share/nginx/html/hls && \
    chown -R nginx:nginx /usr/share/nginx/html/hls && \
    chmod -R 755 /usr/share/nginx/html/hls

# كشف المنفذ
EXPOSE 7860

# نقطة الدخول
CMD ["/start.sh"]

