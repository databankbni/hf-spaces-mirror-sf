from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from curl_cffi import requests
import urllib.parse

app = FastAPI()

# Enable CORS for all domains
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {"status": "ok", "message": "Miruro Proxy is running smoothly!"}

@app.get("/proxy")
def proxy_get(url: str):
    """
    Proxy GET requests using curl_cffi to bypass Cloudflare TLS fingerprinting.
    Usage: /proxy?url=https://www.miruro.tv/api/secure/pipe?e=...
    """
    try:
        decoded_url = urllib.parse.unquote(url)
        
        # We impersonate a modern Chrome browser to match TLS fingerprints
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Referer": "https://www.miruro.tv/",
            "Origin": "https://www.miruro.tv",
        }

        # Use curl_cffi's requests which acts exactly like Chrome's network stack
        response = requests.get(
            decoded_url, 
            impersonate="chrome110", 
            headers=headers, 
            timeout=15
        )
        
        # Return the raw response back to the client
        return Response(
            content=response.content, 
            status_code=response.status_code,
            headers={
                # Forward essential headers if needed, but mostly we just need the content
                "Content-Type": response.headers.get("content-type", "application/json")
            }
        )
    except Exception as e:
        return Response(content=f"{{\"error\": \"{str(e)}\"}}", status_code=500, media_type="application/json")
