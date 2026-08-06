#!/usr/bin/env python3
"""
hf_space_wake.py - Mecanismo de Despertado Inmediato para Hugging Face Spaces
Ubicacion: scripts/hf_space_wake.py
"""

import os
import sys
import time
import json
import logging
import requests
from datetime import datetime, timezone
from pathlib import Path

# ─── Configuracion ──────────────────────────────────────────
HF_TOKEN = os.environ.get("HF_TOKEN", "")
HF_SPACE_NAME = os.environ.get("HF_SPACE_NAME", "Juanv4533/ecosistema-agentes")
HF_SPACE_URL = f"https://{HF_SPACE_NAME.replace('/', '-').lower()}.hf.space"
HF_HEALTH_URL = f"{HF_SPACE_URL}/health"
HF_STATUS_URL = f"https://huggingface.co/api/spaces/{HF_SPACE_NAME}/runtime"
HF_WAKE_URL = HF_HEALTH_URL

STATE_FILE = Path.home() / "ecosistema-agentes-ia/scripts/hf-space-state.json"
LOG_FILE = Path.home() / "ecosistema-agentes-ia/logs/hf-space-wake.log"

WAKE_TIMEOUT = 300
HEALTH_CHECK_INTERVAL = 10

# ─── Telegram Notificaciones ───────────────────────────────
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
TELEGRAM_API_URL = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

# ─── Logging ────────────────────────────────────────────────
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(str(LOG_FILE)),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("hf-wake")


class HFSpaceManager:
    def __init__(self):
        if not HF_TOKEN:
            raise EnvironmentError("HF_TOKEN no configurado")
        self.headers = {
            "Authorization": f"Bearer {HF_TOKEN}",
            "Content-Type": "application/json",
        }
        self._load_state()

    def _load_state(self):
        if STATE_FILE.exists():
            try:
                self.state = json.loads(STATE_FILE.read_text())
            except (json.JSONDecodeError, IOError):
                self.state = {"status": "unknown", "wake_count": 0}
        else:
            self.state = {"status": "unknown", "wake_count": 0}

    def _save_state(self):
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(self.state, indent=2, default=str))

    def _notify_telegram(self, message: str):
        """Envia una notificacion por Telegram."""
        if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
            return
        try:
            requests.post(
                f"{TELEGRAM_API_URL}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"},
                timeout=10,
            )
        except requests.RequestException as e:
            logger.warning(f"Error enviando notificacion Telegram: {e}")

    def get_space_runtime(self):
        try:
            resp = requests.get(HF_STATUS_URL, headers=self.headers, timeout=15)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.error(f"Error consultando runtime: {e}")
            return {"stage": "UNKNOWN", "error": str(e)}

    def is_space_running(self):
        runtime = self.get_space_runtime()
        stage = runtime.get("stage", "UNKNOWN")
        return stage in ("RUNNING", "RUNNING_BUILDING", "UPDATING")

    def wake_space(self):
        logger.info(f"Despertando Space: {HF_SPACE_NAME}")
        self.state["last_wake"] = datetime.now(timezone.utc).isoformat()
        try:
            resp = requests.get(
                HF_HEALTH_URL,
                headers=self.headers,
                timeout=30,
            )
            if resp.status_code in (200, 503):
                logger.info(f"Wake request enviado. Status: {resp.status_code}")
                return True
            return False
        except requests.RequestException as e:
            logger.error(f"Error despertando Space: {e}")
            self._notify_telegram(f"⚠️ <b>HF Space Wake Failed</b>\nNo se pudo despertar {HF_SPACE_NAME}\nError: {e}")
            return False

    def check_health(self):
        try:
            resp = requests.get(HF_HEALTH_URL, headers=self.headers, timeout=10)
            if resp.status_code == 200:
                self.state["last_health_check"] = datetime.now(timezone.utc).isoformat()
                self.state["status"] = "healthy"
                return True
            return False
        except requests.RequestException:
            return False

    def wait_until_ready(self, timeout=WAKE_TIMEOUT):
        logger.info(f"Esperando Space (timeout: {timeout}s)")
        start = time.time()
        attempt = 0
        while time.time() - start < timeout:
            attempt += 1
            elapsed = int(time.time() - start)
            if self.is_space_running() and self.check_health():
                self.state["wake_count"] += 1
                self._save_state()
                logger.info(f"Space listo tras {elapsed}s")
                self._notify_telegram(f"🟢 <b>HF Space Recuperado</b>\n{HF_SPACE_NAME} esta listo tras {elapsed}s")
                return True
            logger.info(f"Intento {attempt} - Esperando... ({elapsed}s)")
            time.sleep(HEALTH_CHECK_INTERVAL)
        logger.error(f"Timeout tras {timeout}s")
        self.state["status"] = "timeout"
        self._save_state()
        self._notify_telegram(f"🔴 <b>HF Space Timeout</b>\n{HF_SPACE_NAME} no respondio tras {timeout}s")
        return False

    def ensure_space_ready(self):
        if self.is_space_running() and self.check_health():
            return True
        if not self.wake_space():
            return False
        return self.wait_until_ready()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="HF Space Wake Manager")
    parser.add_argument("action", choices=["wake", "health", "status", "ensure"])
    args = parser.parse_args()

    try:
        manager = HFSpaceManager()
    except EnvironmentError as e:
        logger.error(str(e))
        sys.exit(1)

    if args.action == "wake":
        success = manager.wake_space()
    elif args.action == "health":
        success = manager.check_health()
    elif args.action == "status":
        runtime = manager.get_space_runtime()
        print(json.dumps(runtime, indent=2))
        sys.exit(0)
    elif args.action == "ensure":
        success = manager.ensure_space_ready()
    else:
        success = False

    print(json.dumps(manager.state, indent=2, default=str))
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
