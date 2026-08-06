#!/usr/bin/env python3
"""
paperclip_bridge.py — Puente entre Paperclip y HF Space
- Recibe webhooks de Paperclip (adapter http) en puerto 8090
- Convierte a llamadas al bridge (hf-space-bridge.sh)
- Actualiza tickets en Paperclip con resultados
- Corre en puerto 8090 de la VM
"""

import asyncio
import json
import logging
import os
import subprocess
import sys
from datetime import datetime
from urllib.parse import quote

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

# ─── Configuración ───────────────────────────────────────────────
HF_SPACE = "https://juanv4533-ecosistema-agentes.hf.space"
PAPERCLIP = "http://127.0.0.1:3100"
PAPERCLIP_COMPANY = "b61e23b9-9199-484d-8fb7-21b57a03f146"
BRIDGE_SCRIPT = "/home/juanvalbuena287/.openclaw/workspace/hf-space-bridge.sh"
LOG_FILE = "/home/juanvalbuena287/.paperclip/bridge.log"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("paperclip_bridge")

# Cliente HTTP compartido (reutiliza conexiones)
client: httpx.AsyncClient | None = None

# ─── Utilidades ──────────────────────────────────────────────────

def get_openclaw_token() -> str:
    """Lee el token del OpenClaw Gateway."""
    config_path = os.path.expanduser("~/.openclaw/openclaw.json")
    try:
        with open(config_path) as f:
            config = json.load(f)
        token = config.get("gateway", {}).get("auth", {}).get("token", "")
        if not token or len(token) < 16:
            logger.warning("Token muy corto o vacío")
        return token
    except Exception as e:
        logger.error(f"Error leyendo token: {e}")
        return ""


def get_paperclip_token() -> str:
    """Lee el board token de Paperclip del config."""
    config_path = os.path.expanduser("~/.paperclip/instances/default/config.json")
    try:
        with open(config_path) as f:
            config = json.load(f)
        # En local_trusted mode, el auth es implícito
        # Retornamos un placeholder — Paperclip local_trusted no requiere token
        return "local-trusted"
    except Exception as e:
        logger.error(f"Error leyendo config de Paperclip: {e}")
        return "local-trusted"


async def call_bridge(prompt: str, agent: str = "claude") -> dict:
    """
    Llama al hf-space-bridge.sh y retorna la respuesta.
    Usa subprocess.run pero en un executor async para no bloquear.
    """
    loop = asyncio.get_event_loop()
    
    def _run():
        try:
            result = subprocess.run(
                ["bash", BRIDGE_SCRIPT, "chat", prompt, agent],
                capture_output=True,
                text=True,
                timeout=600,  # 10 min timeout
            )
            if result.returncode != 0:
                return {"success": False, "error": result.stderr[:500]}
            
            # El bridge script ya extrae el texto de la respuesta
            output = result.stdout.strip()
            if not output:
                return {"success": False, "error": "Respuesta vacía del bridge"}
            
            # Intentar parsear como JSON (por si el bridge devuelve JSON)
            try:
                data = json.loads(output)
                return {"success": True, "response": data}
            except json.JSONDecodeError:
                # El bridge devuelve texto plano extraído del JSON
                return {"success": True, "response": {"text": output}}
                
        except subprocess.TimeoutExpired:
            return {"success": False, "error": "Timeout (600s) esperando respuesta"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    return await loop.run_in_executor(None, _run)


async def update_paperclip_issue(issue_id: str, status: str = None,
                                  comment: str = None) -> dict:
    """Actualiza un ticket en Paperclip via API."""
    global client
    if not client:
        client = httpx.AsyncClient(timeout=30.0)
    
    payload = {}
    if status:
        payload["status"] = status
    if comment:
        payload["comment"] = comment
    
    if not payload:
        return {"success": False, "error": "Nada que actualizar"}
    
    try:
        resp = await client.patch(
            f"{PAPERCLIP}/api/issues/{issue_id}",
            json=payload,
        )
        if resp.status_code in (200, 201):
            return {"success": True, "data": resp.json()}
        else:
            return {"success": False, "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def get_paperclip_issue(issue_id: str) -> dict:
    """Obtiene detalles de un ticket."""
    global client
    if not client:
        client = httpx.AsyncClient(timeout=30.0)
    
    try:
        resp = await client.get(f"{PAPERCLIP}/api/issues/{issue_id}")
        if resp.status_code == 200:
            return {"success": True, "data": resp.json()}
        else:
            return {"success": False, "error": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def get_agent_pending_issue(agent_id: str) -> dict:
    """Busca la tarea asignada pendiente para un agente."""
    global client
    if not client:
        client = httpx.AsyncClient(timeout=30.0)
    
    try:
        # Buscar issues asignados al agente con status todo/in_progress
        resp = await client.get(
            f"{PAPERCLIP}/api/companies/{PAPERCLIP_COMPANY}/issues",
            params={"assigneeAgentId": agent_id, "status": "todo,in_progress"}
        )
        if resp.status_code == 200:
            issues = resp.json()
            if isinstance(issues, list) and issues:
                # Retornar la de mayor prioridad
                return {"success": True, "data": issues[0]}
            elif isinstance(issues, dict) and issues.get("data"):
                issue_list = issues["data"]
                if issue_list:
                    return {"success": True, "data": issue_list[0]}
            return {"success": False, "error": "Sin tareas pendientes"}
        else:
            return {"success": False, "error": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ─── Endpoints ───────────────────────────────────────────────────

app = FastAPI(title="Paperclip Bridge", version="1.0.0")


@app.on_event("startup")
async def startup():
    global client
    client = httpx.AsyncClient(timeout=30.0)
    logger.info("Paperclip Bridge iniciado en puerto 8090")
    logger.info(f"HF Space: {HF_SPACE}")
    logger.info(f"Paperclip: {PAPERCLIP}")


@app.on_event("shutdown")
async def shutdown():
    global client
    if client:
        await client.aclose()
    logger.info("Paperclip Bridge detenido")


@app.get("/health")
async def health():
    """Health check del bridge."""
    # Verificar que Paperclip responde
    pc_ok = False
    try:
        r = httpx.get(f"{PAPERCLIP}/api/health", timeout=5.0)
        pc_ok = r.status_code == 200
    except:
        pass
    
    # Verificar que el bridge script existe
    bridge_ok = os.path.isfile(BRIDGE_SCRIPT)
    
    status = "ok" if (pc_ok and bridge_ok) else "degraded"
    return {
        "status": status,
        "paperclip": "ok" if pc_ok else "error",
        "bridge_script": "ok" if bridge_ok else "missing",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.post("/hermes")
async def handle_hermes(request: Request):
    """
    Recibe webhook de Paperclip para tareas de Hermes.
    Acepta dos formatos:
    - Directo: { "issue_id": "...", "prompt": "..." }
    - Paperclip: { "agentId": "...", "runId": "...", "context": {...} }
    """
    body = await request.json()
    
    # Detectar formato
    if "agentId" in body and "runId" in body:
        # Formato Paperclip adapter http — buscar tarea pendiente
        agent_id = body.get("agentId", "")
        run_id = body.get("runId", "")
        logger.info(f"📨 Tarea Hermes via Paperclip: agent={agent_id}, run={run_id}")
        
        # Buscar tarea pendiente del agente
        issue = await get_agent_pending_issue(agent_id)
        if issue.get("success"):
            issue_data = issue["data"]
            prompt = issue_data.get("description", issue_data.get("title", ""))
            issue_id = issue_data.get("id", "")
            logger.info(f"  Tarea encontrada: {issue_data.get('identifier')} - {issue_data.get('title', '')[:80]}")
        else:
            prompt = f"Tarea asignada via Paperclip (run={run_id})"
            issue_id = ""
            logger.warning(f"  Sin tareas pendientes: {issue.get('error')}")
    else:
        # Formato directo
        prompt = body.get("prompt", "")
        issue_id = body.get("issue_id", "")
        logger.info(f"📨 Tarea Hermes directa: prompt={prompt[:100]}...")
    
    if not prompt:
        raise HTTPException(400, "prompt requerido")
    
    # Llamar al bridge
    result = await call_bridge(prompt, "hermes")
    
    if result.get("success"):
        response_text = result.get("response", {})
        if isinstance(response_text, dict):
            comment = response_text.get("text", json.dumps(response_text, ensure_ascii=False)[:2000])
        else:
            comment = str(response_text)[:2000]
        
        # Actualizar ticket si encontramos issue
        if issue_id:
            await update_paperclip_issue(issue_id, status="in_progress", comment=f"🤖 Hermes trabajando...")
        
        return JSONResponse({
            "success": True,
            "agent": "hermes",
            "response": comment[:500],
        })
    else:
        error = result.get("error", "Error desconocido")
        if issue_id:
            await update_paperclip_issue(issue_id, comment=f"❌ Error en Hermes: {error}")
        raise HTTPException(500, error)


@app.post("/claude")
async def handle_claude(request: Request):
    """
    Recibe webhook de Paperclip para tareas de Claude Code.
    Acepta dos formatos:
    - Directo: { "issue_id": "...", "prompt": "..." }
    - Paperclip: { "agentId": "...", "runId": "...", "context": {...} }
    """
    body = await request.json()
    
    # Detectar formato
    if "agentId" in body and "runId" in body:
        # Formato Paperclip adapter http — buscar tarea pendiente
        agent_id = body.get("agentId", "")
        run_id = body.get("runId", "")
        logger.info(f"💻 Tarea Claude via Paperclip: agent={agent_id}, run={run_id}")
        
        # Buscar tarea pendiente del agente
        issue = await get_agent_pending_issue(agent_id)
        if issue.get("success"):
            issue_data = issue["data"]
            prompt = issue_data.get("description", issue_data.get("title", ""))
            issue_id = issue_data.get("id", "")
            logger.info(f"  Tarea encontrada: {issue_data.get('identifier')} - {issue_data.get('title', '')[:80]}")
        else:
            prompt = f"Tarea asignada via Paperclip (run={run_id})"
            issue_id = ""
            logger.warning(f"  Sin tareas pendientes: {issue.get('error')}")
    else:
        # Formato directo
        prompt = body.get("prompt", "")
        issue_id = body.get("issue_id", "")
        logger.info(f"💻 Tarea Claude directa: prompt={prompt[:100]}...")
    
    if not prompt:
        raise HTTPException(400, "prompt requerido")
    
    # Llamar al bridge
    result = await call_bridge(prompt, "claude")
    
    if result.get("success"):
        response_text = result.get("response", {})
        if isinstance(response_text, dict):
            comment = response_text.get("text", json.dumps(response_text, ensure_ascii=False)[:2000])
        else:
            comment = str(response_text)[:2000]
        
        # Actualizar ticket si encontramos issue
        if issue_id:
            await update_paperclip_issue(issue_id, status="in_progress", comment=f"💻 Claude Code trabajando...")
        
        return JSONResponse({
            "success": True,
            "agent": "claude",
            "response": comment[:500],
        })
    else:
        error = result.get("error", "Error desconocido")
        if issue_id:
            await update_paperclip_issue(issue_id, comment=f"❌ Error en Claude: {error}")
        raise HTTPException(500, error)


@app.post("/webhook")
async def handle_webhook(request: Request):
    """
    Endpoint genérico para webhooks de Paperclip.
    Detecta el agente por el body o headers.
    """
    body = await request.json()
    
    # Paperclip envía eventos de diferentes tipos
    event_type = body.get("event", "")
    issue_id = body.get("issue_id", body.get("issueId", ""))
    
    logger.info(f"📬 Webhook recibido: event={event_type}, issue={issue_id}")
    
    # Si es una asignación de tarea nueva
    if event_type in ("issue.assigned", "issue.created", ""):
        assignee = body.get("assignee", {})
        assignee_name = assignee.get("name", "").lower()
        prompt = body.get("description", body.get("title", ""))
        
        if "hermes" in assignee_name:
            # Redirigir a Hermes
            return await handle_hermes(request)
        elif "claude" in assignee_name or "sherlock" not in assignee_name:
            # Redirigir a Claude
            # Pero necesitamos el request body original
            pass
    
    return JSONResponse({
        "success": True,
        "message": "Webhook recibido",
        "event": event_type,
    })


@app.get("/status/{issue_id}")
async def get_status(issue_id: str):
    """Consulta el estado de un ticket en Paperclip."""
    result = await get_paperclip_issue(issue_id)
    if result.get("success"):
        issue = result["data"]
        return {
            "issue_id": issue_id,
            "identifier": issue.get("identifier"),
            "title": issue.get("title"),
            "status": issue.get("status"),
            "assignee": issue.get("assigneeAgentId"),
        }
    else:
        raise HTTPException(404, "Issue no encontrado")


# ─── Main ────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "paperclip_bridge:app",
        host="127.0.0.1",
        port=8090,
        log_level="info",
    )
