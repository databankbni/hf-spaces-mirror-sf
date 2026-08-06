import os
import re
import base64
import logging
import urllib.parse
import httpx
import time
import socket
import hashlib
import traceback
import ipaddress 
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, Request
from fastapi.responses import Response, RedirectResponse, StreamingResponse, HTMLResponse
STATIC_M3U8_CACHE = {}
CHANNELS_LIST = []
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.on_event("startup")
async def log_ip_on_startup():
    import httpx
    import socket
    print("\n" + "="*50, flush=True)
    url = 'https://icanhazip.com'
    try:
        async with httpx.AsyncClient(verify=False, follow_redirects=True) as client:
            res = await client.get(url, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
            if res.status_code == 200:
                current_ip = res.text.strip()
                print(f" ТЕКУЩИЙ : {current_ip}", flush=True)                
                try:
                    hostname, _, _ = socket.gethostbyaddr(current_ip)
                    print(f"🏢 СИСТЕМНОЕ : {hostname}", flush=True)
                except Exception:
                    print("🏢 РЕАЛЬНЫЙ ", flush=True)
            else:
                print(f"❌ Ошибка: {res.status_code}", flush=True)
    except Exception as e:
        print(f"❌ Ошибка : {str(e)}", flush=True)        
    print("="*50 + "\n", flush=True)
SECRET_KEY = os.getenv("SECRET_KEY", "000")
FIXED_UA = "VLC/3.0.21 LibVLC/3.0.21"
MAINTENANCE_VIDEO = "https://github.com/brawltop8599-boop/ads-stub/raw/refs/heads/main/v.mp4"
limits = httpx.Limits(max_connections=1000, max_keepalive_connections=500)
timeout = httpx.Timeout(60.0, connect=10.0, read=30.0, pool=10.0)
async_client = httpx.AsyncClient(limits=limits, timeout=timeout, verify=False)
CHANNELS_LIST = []
BANNED_IPS = {
    "5.253.66.62", "23.106.249.56", "23.106.253.18", "31.3.156.64", "38.180.180.126", "45.12.25.212", "50.7.41.78", "51.15.78.95", "194.87.43.109", "84.54.120.92", "78.132.192.151",
    "51.68.138.171", "57.128.241.66", "57.129.64.236", "62.109.0.15", "151.115.96.244", "151.115.98.125", "151.189.127.162", "34.83.203.92", "94.219.2.178", "31.23.54.78",
    "65.49.68.194", "67.159.52.63", "72.56.147.72", "72.56.155.133", "88.216.36.40", "185.199.38.107", "185.199.38.107", "46.150.68.219", "31.31.110.73", "37.214.64.218",
    "109.235.48.224", "143.244.46.242", "193.233.217.63", "185.163.26.52", "185.199.38.94", "193.233.216.77", "77.111.246.26", "176.15.248.156", "213.230.86.50", "79.177.147.146",    
    "156.146.61.56", "181.215.60.4", "185.79.139.179", "185.139.138.180", "185.163.26.51", "193.233.216.76", "203.23.179.205", "212.124.5.233", "188.163.98.100", "147.235.223.22",
    "188.163.121.55", "31.40.218.202", "188.163.18.209", "66.249.83.76", "5.45.66.9", "178.68.205.192", "188.163.20.239", "213.135.157.224", "147.235.223.63", "86.105.210.56",
    "178.64.150.136", "91.225.4.12", "109.79.100.122", "178.132.128.23", "37.194.17.81", "212.192.3.110", "195.3.223.172", "147.235.217.3", "176.15.250.171", "194.61.121.53",  
    "176.3.159.78", "31.128.179.118", "46.191.179.59", "92.42.96.222", "37.220.155.232", "45.132.1.175", "150.241.77.48", "176.3.149.143", "84.54.71.15", "2.26.148.155",
    "176.123.8.97", "176.122.5.105", "109.61.17.63", "62.68.152.167", "178.217.208.5", "37.49.229.44", "138.199.198.100", "66.102.9.232", "93.170.136.103", "153.80.242.100",
    "194.44.18.223", "93.170.136.128", "87.123.245.207", "46.55.2.75", "194.4.70.40", "82.207.2.34", "146.120.251.250", "86.105.209.118", "94.124.166.81", "176.121.5.226", 
    "91.211.27.113", "158.173.156.179", "178.158.221.98", "87.248.188.254", "94.156.232.86", "85.239.149.57", "217.118.90.206", "178.68.195.164", "94.232.25.8", "89.209.97.108", 
    "194.61.121.53", "146.120.199.52", "176.59.149.89", "93.223.19.120", "83.146.71.37", "46.150.90.155", "94.158.62.56", "213.230.92.245", "89.223.93.176", 
    "176.2.44.116", "195.114.144.254", "88.201.168.234", 
    "2001:678:6d4:5060::3ead:110", "2a05:45c2:4097:8a00:c02a:b125:7b8:d3ac", "2003:cc:bf4d:1c1a:77e0:492e:451d:a4", "2a05:45c2:404e:1b00:d35b:2e3c:e19e:ab0c",
    "2a0a:4cc0:c1:ea4e:784f:20ff:fe46:d1b1", "2a00:1fa0:c604:e33a:5b7e:e2c6:b58b:5360", "2a00:20:8008:8766:78e8:c27a:537:9d47", "2a00:1fa0:82a8:5b8d:cc51:cf16:701b:71e",
    "2001:9e8:3c3a:d100:96a6:62ce:7b7f:3e06", "2a05:45c2:404e:1b00:6c09:b22c:739f:1eb6", "2a05:45c2:404e:1b00:9503:c66a:1763:ae10", "2a00:1e98:f022:9877:c1ba:4b65:5e85:1c4f", 
	"2a05:45c2:404e:1b00:e78a:165c:ae8f:5dcb"  
}
BANNED_SUBNETS = (
    "213.180.", "87.250.", "5.255.", "205.210.31.", "104.28.", "51.158.201.", "149.154.161.", "94.158.58.", "81.19.141.", "80.66.72.", "91.92.33.", "93.152.224.", 
    "174.136.203.", "45.45.", "161.129.", "104.204.",                 
    "2a09:bac5:", "2a02:3032:", "2a09:bac1:", "2a12:bec4:", "2a01:e5c0:", "2a02:2378:", "2a14:a087:", "2a0e:d604:", "2a06:98c0:", "2001:ac8:", 
    "2a02:4780:", "2001:49f0:", "2a01:4f8:", "2a03:d000:", "2001:16b8:", "2a01:4f9:"                     
)
def block_banned_ips(request: Request) -> bool:
    if request.headers.get('User-Agent') == 'hf-waker-bot':
        return False                
    ua = request.headers.get('User-Agent', '').lower()
    is_search_bot = any(bot in ua for bot in ["google", "bot", "crawler", "spider", "yandex"])    
    ip_raw = request.headers.get('X-Forwarded-For', request.client.host if request.client else "0.0.0.0")
    try:
        ip = ip_raw.split(',')[0].strip()        
        if ip.startswith("10."):
            return False                                
        if is_search_bot or ip in BANNED_IPS or ip.startswith(BANNED_SUBNETS):
            return True                        
    except Exception as e:
        logger.error(f"Ошибка IP: {e}")                
    return False
def get_maintenance_playlist(reason="ACCESS DENIED"):
    m3u = [
        "#EXTM3U",
        f"#EXTINF:-1, --- {reason} ---",
        "#EXTVLCOPT:input-repeat=-1", 
        MAINTENANCE_VIDEO
    ]
    return Response("\n".join(m3u), media_type='application/vnd.apple.mpegurl')
def parse_playlist():
    global CHANNELS_LIST
    if CHANNELS_LIST: return
    content = os.getenv("PLAYLIST_CONTENT", "")
    if not content: return
    try:
        items = re.findall(r'#EXTINF:(.*?),(.*?)\n(http[^\s#]+)', content.replace('\r\n', '\n'))
        CHANNELS_LIST = []
        for attr_str, name, url_str in items:
            t_id = re.search(r'tvg-id="(.*?)"', attr_str)
            t_logo = re.search(r'tvg-logo="(.*?)"', attr_str)
            group = re.search(r'group-title="(.*?)"', attr_str)
            CHANNELS_LIST.append({
                "name": name.strip(), "url": url_str.strip(),
                "tvg_id": t_id.group(1) if t_id else "",
                "tvg_logo": t_logo.group(1) if t_logo else "",
                "group": group.group(1) if group else "Общие"
            })
    except Exception: pass
def encode_url(url: str) -> str:
    return base64.urlsafe_b64encode(url.encode('utf-8')).decode('utf-8').replace('=', '')
def decode_url(encoded_str: str) -> str:
    try:
        missing_padding = len(encoded_str) % 4
        if missing_padding: encoded_str += '=' * (4 - missing_padding)
        return base64.urlsafe_b64decode(encoded_str.encode('utf-8')).decode('utf-8')
    except: return ""
@app.get('/playlist.m3u8')
async def get_proxied_playlist(request: Request):
    if block_banned_ips(request): 
        return RedirectResponse(url=MAINTENANCE_VIDEO)
    parse_playlist()
    if not CHANNELS_LIST: return Response(content="#EXTM3U\n", media_type='application/x-mpegurl')    
    base_proxy = f"{request.url.scheme}://{request.url.netloc}"
    output = ["#EXTM3U"]
    for ch in CHANNELS_LIST:
        meta = f'#EXTINF:-1 tvg-name="{ch["name"]}"'
        if ch["tvg_logo"]: meta += f' tvg-logo="{ch["tvg_logo"]}"'
        if ch["group"]: meta += f' group-title="{ch["group"]}"'
        meta += f',{ch["name"]}'
        output.append(meta)
        encoded_target = encode_url(ch['url'])
        output.append(f"{base_proxy}/s/{encoded_target}.m3u8?k={SECRET_KEY}")
    return Response(content="\n".join(output), media_type='application/x-mpegurl')
@app.get('/s/{info:path}')
async def stream_proxy(info: str, request: Request):
    ban_check = block_banned_ips(request)
    if ban_check: 
        return Response(content="Access Denied", status_code=403)                                
    current_k = request.query_params.get('k', '')
    raw_query = request.url.query
    raw_k_match = re.search(r'k=([^&?\s]+)', raw_query)
    raw_k = raw_k_match.group(1) if raw_k_match else ''        
    if SECRET_KEY and SECRET_KEY != "null":
        if current_k != SECRET_KEY and raw_k != SECRET_KEY:
            logger.warning(f" [ОТКАЗ ДОСТУПА] URL: {request.url}")
            return RedirectResponse(url=MAINTENANCE_VIDEO)
    else:
        if current_k == "null" or current_k == "" or raw_k == "null" or raw_k == "":
            logger.warning(f" [БЛОКИРОВКА] !")
            return RedirectResponse(url=MAINTENANCE_VIDEO)                                    
    clean_info = re.sub(r'\.(m3u8|ts)$', '', info, flags=re.IGNORECASE)
    target_url = decode_url(clean_info)        
    if not target_url or not (target_url.startswith("http://") or target_url.startswith("https://")):
        return RedirectResponse(url=MAINTENANCE_VIDEO)                
    is_m3u8 = ".m3u8" in info.lower()    
    upstream_headers = dict(request.headers)
    upstream_headers.pop("host", None)
    upstream_headers["User-Agent"] = FIXED_UA
    upstream_headers["Referer"] = "https://satq.tv"    
    try:
        if is_m3u8:
            import os
            import time            
            cache_filename = f"cache_{clean_info.split('/')[-1]}.m3u8"
            cache_url_filename = cache_filename + ".url"  
            CACHE_TTL = 10              
            playlist_text = None
            real_final_url = None
            current_time = time.time()                                    
            if os.path.exists(cache_filename) and os.path.exists(cache_url_filename):
                file_mod_time = os.path.getmtime(cache_filename)
                if (current_time - file_mod_time) < CACHE_TTL:
                    with open(cache_filename, "r", encoding="utf-8") as f:
                        playlist_text = f.read()                        
                    with open(cache_url_filename, "r", encoding="utf-8") as f:
                        real_final_url = f.read().strip()            
            if playlist_text is None or real_final_url is None:
                async with httpx.AsyncClient(follow_redirects=True, timeout=15.0) as client:
                    r = await client.get(target_url, headers=upstream_headers)
                    playlist_text = r.text
                    real_final_url = str(r.url)                                
                with open(cache_filename, "w", encoding="utf-8") as f:
                    f.write(playlist_text)
                with open(cache_url_filename, "w", encoding="utf-8") as f:
                    f.write(real_final_url)            
            lines = playlist_text.splitlines()
            processed_lines = []            
            base_proxy = f"{request.url.scheme}://{request.url.netloc}"                        
            parsed_final_url = urllib.parse.urlparse(real_final_url)
            node_base_domain = f"{parsed_final_url.scheme}://{parsed_final_url.netloc}"            
            if '/' in real_final_url:
                base_stream_url = real_final_url.rsplit('/', 1)[0] + '/'
            else:
                base_stream_url = real_final_url                                            
            for line in lines:
                line = line.strip()
                if line and not line.startswith('#'):
                    full_segment_url = line if line.startswith('http') else urllib.parse.urljoin(base_stream_url, line)                    
                    if ".m3u8" in line.lower():
                        final_sub_url = urllib.parse.urljoin(node_base_domain, line) if not line.startswith('http') else line.replace("serv3.iptv11.com", parsed_final_url.netloc)
                        processed_lines.append(f"{base_proxy}/s/{encode_url(final_sub_url)}.m3u8?k={SECRET_KEY}")
                    else:
                        processed_lines.append(f"{base_proxy}/s/{encode_url(full_segment_url)}.ts?k={SECRET_KEY}")
                else:
                    if 'serv3.iptv11.com' in line:
                        line = line.replace('serv3.iptv11.com', parsed_final_url.netloc)
                    processed_lines.append(line)            
            return Response(
                content="\n".join(processed_lines), 
                media_type='application/vnd.apple.mpegurl',
                headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}
            )                    
        response_headers = {
            "Access-Control-Allow-Origin": "*", 
            "X-Accel-Buffering": "no", 
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }        
        async def stream_bytes():
            async with httpx.AsyncClient(follow_redirects=True, timeout=25.0) as client:
                try:
                    async with client.stream("GET", target_url, headers=upstream_headers) as r:
                        if r.status_code in (200, 206):
                            async for chunk in r.aiter_bytes(chunk_size=32768):
                                yield chunk
                        else:
                            yield b""
                except Exception:
                    yield b""
        return StreamingResponse(
            stream_bytes(), 
            status_code=200, 
            headers=response_headers, 
            media_type="video/mp2t"
        )
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        return RedirectResponse(url=MAINTENANCE_VIDEO)
@app.get('/', response_class=HTMLResponse)
async def home(request: Request):
    if block_banned_ips(request):
        return RedirectResponse(url=MAINTENANCE_VIDEO)
    html_content = """
    <!DOCTYPE html>
    <html lang="ru">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>HLS Media Player (Test )</title>
        <script src="https://cdn.jsdelivr.net/npm/hls.js@latest"></script>
        <style>
            body { margin: 0; background-color: #0d0d0d; color: #fff; font-family: sans-serif; display: flex; justify-content: center; align-items: center; height: 100vh; flex-direction: column; }
            .player-box { width: 90%; max-width: 800px; text-align: center; background: #141414; padding: 20px; border-radius: 16px; box-shadow: 0 10px 40px rgba(0,0,0,0.7); border: 1px solid #222; }
            video { width: 100%; aspect-ratio: 16/9; background: #000; border-radius: 10px; outline: none; margin-top: 15px; }
            h2 { font-weight: 400; font-size: 1.3rem; margin: 0; color: #e5e5e5; }
            p { font-size: 0.9rem; color: #666; margin: 5px 0 0 0; }
        </style>
    </head>
    <body>
        <div class="player-box">
            <h2>Тестирование видео-потока HLS</h2>
            <p>Статус трансляции: <span style="color: #4caf50;">Активна</span></p>
            <video id="video" controls playsinline></video>
        </div>
        <script>
            var video = document.getElementById('video');
            // Ссылка на твой поток
            var videoSrc = 'https://o10.anwap.be/ohls/Bozp5Yv50D2PC9p5TJBqig/1752645154/Kto_ya-1997_(anwap.org).m3u8';
            if (Hls.isSupported()) {
                var hls = new Hls();
                hls.loadSource(videoSrc);
                hls.attachMedia(video);
            } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
                video.src = videoSrc;
            }
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content, status_code=200)
if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=7860, log_level="info")