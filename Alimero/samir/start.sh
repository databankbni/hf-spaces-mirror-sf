#!/bin/sh

# 1. إعداد المسارات
HLS_PATH="/usr/share/nginx/html/hls"
mkdir -p "$HLS_PATH"

# 2. تشغيل Nginx في الخلفية
nohup nginx -c /etc/nginx/nginx.conf > /dev/null 2>&1 &

# 3. دالة تشغيل البث (معدلة للاستقرار الدائم 24/7)
run_stream() {
    NAME=$1
    URL=$2
    # حلقة while تضمن إعادة تشغيل ffmpeg فور توقفه لأي سبب
    while true; do
        ffmpeg -re -rtbufsize 32M -i "$URL" \
            -c copy -f hls \
            -hls_time 4 -hls_list_size 5 -hls_flags delete_segments \
            -reconnect 1 -reconnect_at_eof 1 -reconnect_streamed 1 -reconnect_delay_max 10 \
            -max_muxing_queue_size 999 -loglevel error \
            "$HLS_PATH/$NAME.m3u8" >> "/tmp/${NAME}.log" 2>&1
        
        echo "القناة $NAME توقفت، إعادة التشغيل بعد 5 ثوانٍ..." >> "/tmp/restart.log"
        sleep 5
    done &
}

# 4. تشغيل القنوات (مع فواصل زمنية للبدء التدريجي)
# استبدل الروابط أدناه بروابط المصدر الخاصة بك
run_stream "ch1"  "http://pro.neoplayer-sh13.com/live/majdxessa/efa7c888e3/285707.ts" ; sleep 2
run_stream "ch2"  "http://pro.jekol.cfd/play/live.php?mac=00:1A:79:f9:23:33&stream=1201143&extension=ts" ; sleep 2
run_stream "ch3"  "http://specialdn.com//live/2304c2ee89/hayatusa/1341000.ts" ; sleep 2
run_stream "ch4"  "http://specialdn.com/live/3ec74c8c6d/5c76aa81db/1340999.ts" ; sleep 2
run_stream "ch5"  "http://accesiptv.xyz/play/live.php?mac=00:1A:79:A5:E4:31&stream=1389606&extension=ts" ; sleep 2
run_stream "ch6"  "http://vod.supremetv.live/play/live.php?mac=00:1A:79:6C:B6:8C&stream=1411374&extension=ts" ; sleep 2
run_stream "ch7"  "http://pro.jekol.cfd/play/live.php?mac=00:1A:79:80:d5:32&stream=2021328&extension=ts" ; sleep 2
run_stream "ch8"  "http://accesiptv.xyz/play/live.php?mac=00:1A:79:A5:E4:31&stream=1016920&extension=ts" ; sleep 2
run_stream "ch9"  "http://accesiptv.xyz/play/live.php?mac=00:1A:79:C9:F7:86&stream=1341000&extension=ts" ; sleep 2
run_stream "ch10" "http://vod.supremetv.live/play/live.php?mac=00:1A:79:9B:03:4E&stream=1411374&extension=ts" ; sleep 2
run_stream "ch11" "http://exclusifott.pro/play/live.php?mac=00:1A:79:34:5F:7F&stream=1411373&extension=ts" ; sleep 2
run_stream "ch12" "http://mag.jee-ott.xyz/play/live.php?mac=00:1A:79:00:14:D5&stream=1411396&extension=ts" ; sleep 2
run_stream "ch13" "http://var8k.cc:8080/live/971509833450/8484754997/697811.ts" ; sleep 2
run_stream "ch14" "http://var8k.cc:8080/live/Gamilalo1/5455976757/697811.m3u8" ; sleep 2
run_stream "ch15" "http://var8k.cc:8080/live/nadyahsn3/hasannd3/697811.m3u8" ; sleep 2
run_stream "ch16" "http://var8k.cc:8080/live/jc6lvr9iai/yq3fjndmbv/697811.m3u8" ; sleep 2
run_stream "ch17" "http://var8k.cc:8080/live/0737581158/3949139224/697811.ts" ; sleep 2
run_stream "ch18" "http://bazoka.co/live/Yallakora.Liverpool/Liverpool.room/147952.ts" ; sleep 2
run_stream "ch19" "http://iptvch.com:2082/live/Alfara12/ZaKcF6eQKsZc/315006.ts" ; sleep 2
run_stream "ch20" "http://16k.xyz:2082/live/Azzamabot/auLhtV2Pn3/310757.ts"
# 5. حلقة التنظيف الدورية (كل 5 دقائق)
while true; do
    find "$HLS_PATH" -name "*.ts" -type f -mmin +5 -delete
    sleep 300
done

