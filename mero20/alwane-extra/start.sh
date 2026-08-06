#!/bin/sh
mkdir -p /usr/share/nginx/html/hls
chmod 755 /usr/share/nginx/html/hls

# تنظيف عند إيقاف الكونتينر
trap 'echo "Stopping..."; pkill -f "ffmpeg.*hls_segment_filename"; exit 0' TERM INT

# تشغيل nginx
nginx || echo "nginx already running or failed to start (check config/logs)"

UA="Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/102.0.0.0 Safari/537.36"

# اكتشاف ترميز الفيديو HEVC
detect_video_tag() {
    URL="$1"
    CODEC=$(ffprobe -v error -select_streams v:0 \
        -show_entries stream=codec_name \
        -of default=noprint_wrappers=1:nokey=1 \
        -user_agent "$UA" \
        -rw_timeout 5000000 \
        "$URL" 2>/dev/null)
    case "$CODEC" in
        hevc) echo "hvc1" ;;
        *) echo "" ;;
    esac
}

# اكتشاف ترميز الصوت (هل هو AAC أم لا)
detect_audio_codec() {
    URL="$1"
    ACODEC=$(ffprobe -v error -select_streams a:0 \
        -show_entries stream=codec_name \
        -of default=noprint_wrappers=1:nokey=1 \
        -user_agent "$UA" \
        -rw_timeout 5000000 \
        "$URL" 2>/dev/null)
    if [ "$ACODEC" = "aac" ]; then
        echo "aac"
    else
        echo "other"
    fi
}

# دالة البث فائقة المرونة مع شفاء ذاتي
start_stream() {
    NAME="$1"
    URL="$2"

    echo "$URL" | grep -q "ضع_رابط" && return
    pgrep -f "ffmpeg.*${NAME}\.m3u8" > /dev/null && return

    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Probing codecs for: $NAME"

    # فحص الفيديو
    VIDEO_TAG=$(detect_video_tag "$URL")
    if [ -z "$VIDEO_TAG" ]; then
        TAG_ARGS=""
    else
        TAG_ARGS="-tag:v $VIDEO_TAG"
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] $NAME -> HEVC detected, using -tag:v $VIDEO_TAG"
    fi

    # فحص الصوت
    AUDIO_TYPE=$(detect_audio_codec "$URL")
    if [ "$AUDIO_TYPE" = "aac" ]; then
        AUDIO_ARGS="-c:a copy"
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] $NAME -> Audio is already AAC, copying."
    else
        AUDIO_ARGS="-c:a aac -b:a 128k -ar 44100 -ac 2"
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] $NAME -> Audio is not AAC, transcoding to AAC 128k."
    fi

    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting: $NAME"

    # حلقة شفاء ذاتي: تُعيد تشغيل ffmpeg فور تعطله
    while true; do
        ffmpeg -user_agent "$UA" \
            -reconnect 1 \
            -reconnect_streamed 1 \
            -reconnect_delay_max 2 \
            -reconnect_on_http_error 4xx,5xx \
            -reconnect_at_eof 1 \
            -reconnect_on_network_error 1 \
            -rw_timeout 20000000 \
            -timeout 20000000 \
            -max_delay 5000000 \
            -err_detect ignore_err \
            -correct_ts_overflow 0 \
            -avoid_negative_ts make_zero \
            -fflags +genpts+discardcorrupt+igndts+flush_packets \
            -analyzeduration 1000000 \
            -probesize 1000000 \
            -i "$URL" \
            -map 0:v -c:v copy $TAG_ARGS \
            -map 0:a? \
            $AUDIO_ARGS \
            -f hls \
            -hls_time 4 \
            -hls_list_size 10 \
            -hls_flags delete_segments+omit_endlist \
            -hls_segment_type mpegts \
            -hls_segment_filename "/usr/share/nginx/html/hls/${NAME}_%03d.ts" \
            "/usr/share/nginx/html/hls/${NAME}.m3u8" \
            > "/tmp/${NAME}_ffmpeg.log" 2>&1

        echo "[$(date '+%Y-%m-%d %H:%M:%S')] ffmpeg for $NAME stopped. Restarting in 1 sec..."
        sleep 1
    done &
}

# ---------------------- 6 قنوات افتراضية ----------------------
while true; do
    start_stream "AAAA" "link_here"
    start_stream "channel_02" "ضع_رابط_القناة_2"
    start_stream "channel_03" "ضع_رابط_القناة_3"
    start_stream "channel_04" "ضع_رابط_القناة_4"
    start_stream "channel_05" "ضع_رابط_القناة_5"
    start_stream "channel_06" "ضع_رابط_القناة_6"

    # تنظيف الشرائح القديمة
    find /usr/share/nginx/html/hls -name "*.ts" -mmin +3 -delete 2>/dev/null

    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 🟢 STILL_ALIVE: HLS Stream Server active..."
    sleep 10
done