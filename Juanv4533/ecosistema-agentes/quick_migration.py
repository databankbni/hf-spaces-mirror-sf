#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from pathlib import Path
import httpx

# Supabase credentials from .env
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    print("Error: Supabase credentials not found in environment")
    sys.exit(1)

# Table name
TABLE_NAME = "agent_knowledge_base"

# Base URL for Supabase API
API_URL = f"{SUPABASE_URL}/rest/v1/{TABLE_NAME}"

headers = {
    "apikey": SUPABASE_SERVICE_ROLE_KEY,
    "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
    "Content-Type": "application/json",
}

def read_text_file(path):
    with open(path, "r") as f:
        return f.read()

def insert_to_supabase(record):
    payload = {
        "source_agent": record["source_agent"],
        "category": record["category"],
        "title": record["title"],
        "raw_content": record["raw_content"],
        "metadata": json.dumps(record["metadata"])
    }
    response = httpx.post(API_URL, headers=headers, json=payload, timeout=30.0)
    if response.status_code != 201:
        print(f"Error inserting {record['title']}: {response.status_code} {response.text}")
        return False
    return True

def main():
    print("Starting quick data extraction...")
    
    records = []
    
    # 1. openclaw.json
    openclaw_path = Path("/home/juanvalbuena287/.openclaw/openclaw.json")
    records.append({
        "source_agent": "openclaw",
        "category": "configuration",
        "title": "openclaw_config",
        "raw_content": read_text_file(openclaw_path),
        "metadata": {"file_path": str(openclaw_path)}
    })
    
    # 2. .env
    env_path = Path("/home/juanvalbuena287/.openclaw/.env")
    records.append({
        "source_agent": "openclaw",
        "category": "configuration",
        "title": "environment_variables",
        "raw_content": read_text_file(env_path),
        "metadata": {"file_path": str(env_path)}
    })
    
    # 3. claude_settings.json
    claude_path = Path("/home/juanvalbuena287/.openclaw/workspace/claude_settings.json")
    records.append({
        "source_agent": "claude",
        "category": "configuration",
        "title": "claude_settings",
        "raw_content": read_text_file(claude_path),
        "metadata": {"file_path": str(claude_path)}
    })
    
    # 4. git log (already captured earlier)
    git_log = subprocess.check_output([
        "git", "log", "-n", "20", "--pretty=format:%h - %an, %ar : %s"
    ], cwd="/home/juanvalbuena287/.openclaw/workspace", text=True)
    
    records.append({
        "source_agent": "claude",
        "category": "git_history",
        "title": "git_commits",
        "raw_content": git_log,
        "metadata": {"repo_path": "/home/juanvalbuena287/.openclaw/workspace"}
    })
    
    # 5. Sample session file (first one)
    session_dir = Path("/home/juanvalbuena287/.openclaw/agents")
    session_files = list(session_dir.glob("*.json"))[:5]  # Limit to 5 files
    for session_file in session_files:
        records.append({
            "source_agent": "openclaw",
            "category": "session",
            "title": session_file.name,
            "raw_content": read_text_file(session_file),
            "metadata": {"file_path": str(session_file)}
        })
    
    # 6. Sample markdown file
    md_files = list(Path("/home/juanvalbuena287/.openclaw/workspace-hermes").glob("*.md"))[:3]
    for md_file in md_files:
        records.append({
            "source_agent": "hermes",
            "category": "documentation",
            "title": md_file.name,
            "raw_content": read_text_file(md_file),
            "metadata": {"file_path": str(md_file)}
        })
    
    print(f"Prepared {len(records)} records for insertion")
    
    # Batch insertion
    batch_size = 5
    inserted_count = 0
    for i in range(0, len(records), batch_size):
        batch = records[i:i+batch_size]
        print(f"Inserting batch {i//batch_size + 1}, {len(batch)} records...")
        for record in batch:
            if insert_to_supabase(record):
                inserted_count += 1
        print(f"Batch {i//batch_size + 1} completed. Total inserted: {inserted_count}")
    
    # Validation
    print("\nValidating migration...")
    validation_url = f"{SUPABASE_URL}/rest/v1/{TABLE_NAME}"
    validation_headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json"
    }
    resp = httpx.get(validation_url, headers=validation_headers, timeout=30.0)
    if resp.status_code == 200:
        # Count records by making a count request
        count_resp = httpx.get(f"{validation_url}?select=count", headers=validation_headers, timeout=30.0)
        if count_resp.status_code == 200:
            count = count_resp.json().get("count", 0)
            print(f"✅ Migration successful! {count} records inserted into {TABLE_NAME}")
        else:
            print(f"❌ Count validation failed: {count_resp.status_code}")
    else:
        print(f"❌ Validation request failed: {resp.status_code}")

if __name__ == "__main__":
    main()