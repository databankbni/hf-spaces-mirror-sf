import os
import json
import httpx
import base64
import secrets
import uuid
import asyncio
import time
import logging
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
import analytics

app = FastAPI(title="Elemento Frontend Proxy")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# URL of the private Backend Space
BACKEND_URL = os.environ.get("BACKEND_URL", "https://salvi-fs-scouting-dashboard.hf.space")
HF_TOKEN = os.getenv("HF_TOKEN", "")

# --- SESSION AUTHENTICATION ---
SESSION_SECRET = os.getenv("SESSION_SECRET", secrets.token_hex(32))

async def session_auth(request: Request, call_next):
    path = request.url.path
    # Check if auth is configured
    app_users_env = os.getenv("APP_USERS")
    username_env = os.getenv("APP_USERNAME")
    password_env = os.getenv("APP_PASSWORD")
    
    if not app_users_env and not username_env and not password_env:
        return await call_next(request) # Auth disabled
    
    # Fully Public Paths (No login required)
    public_prefixes = (
        "/login.html", 
        "/api/auth/", 
        "/player/", 
        "/css/", 
        "/js/", 
        "/img/", 
        "/api/datascouting/player/", 
        "/api/data/logo/", 
        "/api/scoring/player_rank",
        "/favicon.ico",
        "/logo.png",
        "/logo_textonly.png",
        "/company_logo.png",
        # Player Hub IFrames & their APIs
        "/report.html",
        "/som_engine.html",
        "/h2h.html",
        "/api/report/generate",
        "/api/som/",
        "/api/h2h/compare",
        "/api/scoring/radar",
        "/api/moneyball/"
    )
    
    if path == "/login.html" or path.startswith(public_prefixes):
        # Even for public paths, we can track usage
        username = request.session.get("username", "Guest")
        guest_id = request.cookies.get("guest_id", str(uuid.uuid4()))
        client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "")
        asyncio.create_task(
            asyncio.to_thread(analytics.tracker.log_event, username, guest_id, path, client_ip)
        )
        response = await call_next(request)
        if not request.cookies.get("guest_id") and hasattr(response, "set_cookie"):
            response.set_cookie(key="guest_id", value=guest_id, max_age=86400 * 30, httponly=True)
            
        # Prevent guests from bypassing login by visiting standalone HTML tools directly
        is_authenticated = request.session.get("authenticated", False)
        if path in ("/report.html", "/som_engine.html") and not is_authenticated:
            if not request.query_params.get("id"):
                return RedirectResponse(url="/login.html")
        # H2H is allowed without login when accessed from player hub (playerA parameter)
        if path == "/h2h.html" and not is_authenticated:
            if not request.query_params.get("id") and not request.query_params.get("playerA"):
                return RedirectResponse(url="/login.html")
                
        return response
        
        
    # Check session
    is_authenticated = request.session.get("authenticated", False)
    username = request.session.get("username", "Guest")
    
    # Check Guest ID
    guest_id = request.cookies.get("guest_id")
    if not guest_id and not is_authenticated:
        guest_id = str(uuid.uuid4())
        
    session_identifier = request.session.get("session_id", guest_id)
    if is_authenticated and "session_id" not in request.session:
        session_identifier = str(uuid.uuid4())
        request.session["session_id"] = session_identifier
        
    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "")

    # Check path authorization
    authorized = False
    if path == "/login.html" or path.startswith(public_prefixes):
        authorized = True
    elif is_authenticated:
        authorized = True

    if authorized:
        # Log the action (run in background to not block)
        asyncio.create_task(
            asyncio.to_thread(analytics.tracker.log_event, username, session_identifier, path, client_ip)
        )
        
        response = await call_next(request)
        
        # If it's a new guest, set the cookie
        if not is_authenticated and not request.cookies.get("guest_id") and hasattr(response, "set_cookie"):
            response.set_cookie(key="guest_id", value=guest_id, max_age=86400 * 30, httponly=True)
            
        return response
        
    # Unauthenticated actions
    if path.startswith("/api/"):
        return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
    else:
        # Redirect HTML requests to login
        return RedirectResponse(url="/login.html", status_code=302)

app.add_middleware(BaseHTTPMiddleware, dispatch=session_auth)
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET, max_age=86400 * 7, same_site="none", https_only=True) # 7 days

# --- LOGIN ENDPOINTS ---
from pydantic import BaseModel

class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/api/auth/login")
async def login(credentials: LoginRequest, request: Request):
    app_users_env = os.getenv("APP_USERS")
    username_env = os.getenv("APP_USERNAME")
    password_env = os.getenv("APP_PASSWORD")
    
    req_user = credentials.username
    req_pass = credentials.password
    
    authenticated = False
    
    if app_users_env:
        try:
            users_dict = json.loads(app_users_env)
            if req_user in users_dict and users_dict[req_user] == req_pass:
                authenticated = True
        except json.JSONDecodeError:
            pass
            
    if not authenticated and (username_env or password_env):
        if (not username_env or req_user == username_env) and (not password_env or req_pass == password_env):
            authenticated = True
            
    if authenticated:
        request.session["authenticated"] = True
        request.session["username"] = req_user
        return {"success": True}
        
    raise HTTPException(status_code=401, detail="Invalid username or password")

@app.post("/api/auth/logout")
async def logout(request: Request):
    request.session.clear()
    return {"success": True}


@app.get("/api/auth/me")
async def get_me(request: Request):
    username = request.session.get("username")
    is_authenticated = request.session.get("authenticated", False)
    
    admin_users = [u.strip() for u in os.getenv("ADMIN_USERS", "Elemento_admin").split(",") if u.strip()]
    is_admin = username in admin_users if username else False
    
    return {
        "authenticated": is_authenticated,
        "username": username,
        "is_admin": is_admin
    }

# --- ADMIN ANALYTICS ENDPOINTS ---
@app.get("/api/admin/stats")
async def get_admin_stats(request: Request):
    username = request.session.get("username")
    admin_users = [u.strip() for u in os.getenv("ADMIN_USERS", "Elemento_admin").split(",") if u.strip()]
    if username not in admin_users:
        return JSONResponse(status_code=403, content={"detail": "Forbidden: Admin access only"})
    return analytics.tracker.get_stats()

@app.get("/admin")
@app.get("/admin.html")
async def get_admin_page(request: Request):
    username = request.session.get("username")
    admin_users = [u.strip() for u in os.getenv("ADMIN_USERS", "Elemento_admin").split(",") if u.strip()]
    if username not in admin_users:
        return RedirectResponse(url="/login.html", status_code=302)
    file_path = os.path.join("src", "web", "static", "admin.html")
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Admin UI not found")
    with open(file_path, "r", encoding="utf-8") as f:
        html = f.read()
    return HTMLResponse(content=html)

# Global HTTPX Client with Connection Pooling
# Normal client follows redirects (fixes HF load balancer network errors on APIs)
http_client = httpx.AsyncClient(
    limits=httpx.Limits(max_keepalive_connections=50, max_connections=100),
    follow_redirects=True
)

# No-redirect client exclusively for logos to prevent Proxy IP rate limits from HF CDN
http_client_no_redirects = httpx.AsyncClient(
    limits=httpx.Limits(max_keepalive_connections=50, max_connections=100),
    follow_redirects=False
)

@app.on_event("shutdown")
async def shutdown_event():
    await http_client.aclose()
    await http_client_no_redirects.aclose()

import time

PROXY_CACHE = {}
CACHE_TTL = 300 # 5 minutes

# --- PROXY /API/ ROUTES ---
@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy_api(request: Request, path: str):
    import asyncio
    url = f"{BACKEND_URL.rstrip('/')}/api/{path}"
    
    cache_key = None
    if request.method in ("GET", "HEAD") and not path.startswith("shortlist/"):
        cache_key = f"{url}?{request.url.query}"
        if cache_key in PROXY_CACHE:
            entry = PROXY_CACHE[cache_key]
            if time.time() - entry["time"] < CACHE_TTL:
                return Response(
                    content=entry["content"],
                    status_code=entry["status_code"],
                    headers=entry["headers"]
                )

    # We MUST NOT forward HuggingFace ingress headers (like X-Forwarded-Host) 
    # because the target HuggingFace Space will reject them with 400 Bad Request.
    safe_headers = {}
    for h in ["content-type", "accept", "user-agent", "referer", "origin", "accept-language", "sec-fetch-dest", "sec-fetch-mode", "sec-fetch-site"]:
        if h in request.headers:
            safe_headers[h] = request.headers[h]
        
    if HF_TOKEN:
        safe_headers["Authorization"] = f"Bearer {HF_TOKEN}"
        
    # Inject user tracking headers for the backend
    safe_headers["X-User-Name"] = request.session.get("username", "Guest")
    safe_headers["X-Guest-ID"] = request.cookies.get("guest_id", "Unknown")
    safe_headers["X-Session-ID"] = request.session.get("session_id", "Unknown")
    
    body = await request.body()
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            proxy_req = http_client.build_request(
                method=request.method,
                url=url,
                headers=safe_headers,
                content=body,
                params=request.query_params,
                timeout=60.0
            )
            
            if path.startswith("data/logo/"):
                proxy_resp = await http_client_no_redirects.send(proxy_req)
            else:
                proxy_resp = await http_client.send(proxy_req)
            
            # If rate limited by Hugging Face, back off and retry
            if proxy_resp.status_code == 429 and attempt < max_retries - 1:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
                
            resp_headers = {k: v for k, v in proxy_resp.headers.items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding", "connection")}
            
            if cache_key and proxy_resp.status_code == 200:
                PROXY_CACHE[cache_key] = {
                    "time": time.time(),
                    "content": proxy_resp.content,
                    "status_code": proxy_resp.status_code,
                    "headers": resp_headers
                }
                
            return Response(
                content=proxy_resp.content,
                status_code=proxy_resp.status_code,
                headers=resp_headers
            )
        except httpx.RequestError as e:
            if attempt < max_retries - 1:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            raise HTTPException(status_code=502, detail=f"Error connecting to backend: {str(e)}")

@app.get("/player/{wyscout_id}")
async def get_player_hub(request: Request, wyscout_id: str):
    # Pass wyscout_id to the html template or just serve the html file
    # The javascript inside player_hub.html will read the ID from the URL path.
    file_path = os.path.join("src", "web", "static", "player_hub.html")
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Player Hub UI not found")
    with open(file_path, "r", encoding="utf-8") as f:
        html = f.read()
    return HTMLResponse(content=html)

# Mount static files (html=True allows resolving /data_scouting.html automatically)
app.mount("/", StaticFiles(directory="src/web/static", html=True), name="static")

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=7860)

