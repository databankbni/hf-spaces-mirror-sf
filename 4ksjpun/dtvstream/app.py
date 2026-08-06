from fastapi import FastAPI, Response, Request
from fastapi.responses import StreamingResponse
import requests
from urllib.parse import urljoin
import logging
import base64

# Logging setup
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI()

ORIGINAL_URL = "https://fxeffi27.store/live/87732512p/11253892/1369005.m3u8"
BASE_URL = "https://fxeffi27.store/live/87732512p/11253892/"

# Standard User-Agent
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Accept": "*/*"
}

@app.get("/")
def home():
    return {"message": "IPTV Full Proxy is running! Stream URL is /stream.m3u8"}

@app.get("/stream.m3u8")
def get_stream(request: Request):
    logger.info("Player ne M3U8 playlist request ki hai...")
    try:
        res = requests.get(ORIGINAL_URL, headers=HEADERS, timeout=10)
        
        if res.status_code != 200:
            return {"error": "Original server se playlist nahi mili."}

        lines = res.text.split('\n')
        new_lines = []
        host_url = str(request.base_url).rstrip("/")
        
        for line in lines:
            line = line.strip()
            if line and not line.startswith('#'):
                absolute_url = line if line.startswith('http') else urljoin(BASE_URL, line)
                encoded_url = base64.b64encode(absolute_url.encode()).decode()
                line = f"{host_url}/proxy_ts?url={encoded_url}"
            new_lines.append(line)
        
        return Response(content='\n'.join(new_lines), media_type="application/vnd.apple.mpegurl")
        
    except Exception as e:
        logger.error(f"Error: {str(e)}")
        return {"error": str(e)}

@app.get("/proxy_ts")
def proxy_ts(url: str):
    try:
        decoded_url = base64.b64decode(url).decode()
        logger.info(f"Streaming TS chunk: {decoded_url.split('/')[-1]}")
        
        # Data ko chunk by chunk stream karne ka function
        def iterfile():
            with requests.get(decoded_url, headers=HEADERS, stream=True, timeout=15) as r:
                r.raise_for_status()
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        yield chunk

        # StreamingResponse se player ko real-time data milega
        return StreamingResponse(iterfile(), media_type="video/mp2t")
        
    except Exception as e:
        logger.error(f"TS fetch error: {str(e)}")
        return Response(status_code=500)
        