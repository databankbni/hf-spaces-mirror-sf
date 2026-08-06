import json
import os
import uuid
from datetime import datetime, timedelta
import threading

class AnalyticsTracker:
    def __init__(self, log_file="data/usage_logs.json"):
        self.log_file = log_file
        self.lock = threading.Lock()
        self.events = []
        self._ensure_file()
        self._load_events()

    def _ensure_file(self):
        os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
        if not os.path.exists(self.log_file):
            with open(self.log_file, "w", encoding="utf-8") as f:
                json.dump([], f)

    def _load_events(self):
        with self.lock:
            try:
                with open(self.log_file, "r", encoding="utf-8") as f:
                    self.events = json.load(f)
            except Exception:
                self.events = []

    def _save_events(self):
        with self.lock:
            # Keep only last 5000 events to prevent massive file growth
            if len(self.events) > 5000:
                self.events = self.events[-5000:]
            try:
                with open(self.log_file, "w", encoding="utf-8") as f:
                    json.dump(self.events, f)
            except Exception as e:
                print(f"Failed to save analytics: {e}")

    def log_event(self, username: str, session_id: str, path: str, ip: str = ""):
        event = {
            "timestamp": datetime.now().isoformat(),
            "username": username,
            "session_id": session_id,
            "path": path,
            "ip": ip
        }
        with self.lock:
            self.events.append(event)
        
        # Async-safe save would be better, but for low traffic this is fine.
        self._save_events()

    def get_stats(self):
        with self.lock:
            events = self.events.copy()
            
        now = datetime.now()
        total_hits_24h = 0
        top_paths = {}
        
        user_profiles = {}
        
        for e in events:
            try:
                dt = datetime.fromisoformat(e["timestamp"])
                if now - dt <= timedelta(hours=24):
                    total_hits_24h += 1
                    
                    user = e.get("username", "Guest")
                    session = e.get("session_id", "Unknown")
                    identity_key = user if user != "Guest" else f"Guest_{session}"
                    
                    admin_users = [u.strip() for u in os.getenv("ADMIN_USERS", "Elemento_admin").split(",") if u.strip()]
                    if user == "Guest":
                        role = "Guest"
                    elif user in admin_users:
                        role = "Admin"
                    else:
                        role = "User"
                    
                    path = e.get("path", "")
                    
                    if identity_key not in user_profiles:
                        user_profiles[identity_key] = {
                            "username": user,
                            "session_id": session,
                            "role": role,
                            "ip": e.get("ip", ""),
                            "last_active": e.get("timestamp"),
                            "total_actions": 0,
                            "last_action": path
                        }
                    
                    user_profiles[identity_key]["total_actions"] += 1
                    
                    if e.get("timestamp") > user_profiles[identity_key]["last_active"]:
                        user_profiles[identity_key]["last_active"] = e.get("timestamp")
                        user_profiles[identity_key]["ip"] = e.get("ip", "")
                        if not path.endswith((".css", ".js", ".png", ".jpg", ".ico")):
                            user_profiles[identity_key]["last_action"] = path

                    # Ignore purely static assets for top paths
                    if not path.endswith((".css", ".js", ".png", ".jpg", ".ico", "/api/auth/login", "/api/datascouting/metadata", "/api/scoring/metrics", "/api/templates", "/api/som/models")):
                        top_paths[path] = top_paths.get(path, 0) + 1
            except ValueError:
                pass
                
        sorted_paths = sorted(top_paths.items(), key=lambda x: x[1], reverse=True)[:15]
        recent_events = sorted(events, key=lambda x: x.get("timestamp", ""), reverse=True)[:50]
        
        active_users_list = list(user_profiles.values())
        active_users_list.sort(key=lambda x: x["last_active"], reverse=True)
        
        return {
            "active_admins_24h": len([u for u in active_users_list if u["role"] == "Admin"]),
            "active_guests_24h": len([u for u in active_users_list if u["role"] in ("Guest", "User")]),
            "total_hits_24h": total_hits_24h,
            "top_paths": [{"path": k, "hits": v} for k, v in sorted_paths],
            "recent_events": recent_events,
            "active_users": active_users_list
        }

tracker = AnalyticsTracker()
