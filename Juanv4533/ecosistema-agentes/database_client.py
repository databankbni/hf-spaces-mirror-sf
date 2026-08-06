import os
from supabase import create_client, Client
from typing import Optional, Dict, Any
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class SupabaseLogger:
    def __init__(self):
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        if not url or not key:
            logger.warning("Supabase credentials not found; logging to Supabase disabled.")
            self.client: Optional[Client] = None
        else:
            try:
                self.client: Client = create_client(url, key)
                logger.info("Supabase client initialized.")
            except Exception as e:
                logger.error(f"Failed to initialize Supabase client: {e}")
                self.client = None

    def log_agent_event(self, agent_name: str, endpoint: str, status_code: int, log_content: str, metadata: Optional[Dict[str, Any]] = None):
        if not self.client:
            logger.debug("Supabase client not available; skipping log.")
            return
        data = {
            "timestamp": datetime.utcnow().isoformat(),
            "agent_name": agent_name,
            "endpoint": endpoint,
            "status_code": status_code,
            "log_content": log_content,
            "metadata": metadata or {}
        }
        try:
            self.client.table("agent_logs").insert(data).execute()
            logger.debug(f"Logged to Supabase: {agent_name} {endpoint}")
        except Exception as e:
            logger.error(f"Failed to write log to Supabase: {e}")

# Singleton instance
supabase_logger = SupabaseLogger()

def log_event(agent_name: str, endpoint: str, status_code: int, log_content: str, metadata: Optional[Dict[str, Any]] = None):
    supabase_logger.log_agent_event(agent_name, endpoint, status_code, log_content, metadata)