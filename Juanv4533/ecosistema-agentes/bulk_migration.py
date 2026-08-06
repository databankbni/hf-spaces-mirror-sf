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

def read_json_file(path):
    with open(path, "r") as f:
        return json.load(f)

def read_text_file(path):
    with open(path, "r") as f:
        return f.read()

def extract_openclaw_data():
    data = []
    
    # openclaw.json
    openclaw_path = Path("/home/juanvalbuena287/.openclaw/openclaw.json")
    openclaw_content = read_text_file(openclaw_path)
    data.append({
        "source_agent": "openclaw",
        "category": "configuration",
        "title": "openclaw_config",
        "raw_content": openclaw_content,
        "metadata": {"file_path": str(openclaw_path)}
    })
    
    # .env
    env_path = Path("/home/juanvalbuena287/.openclaw/.env")
    env_content = read_text_file(env_path)
    data.append({
        "source_agent": "openclaw",
        "category": "configuration",
        "title": "environment_variables",
        "raw_content": env_content,
        "metadata": {"file_path": str(env_path)}
    })
    
    # session JSON files
    session_dir = Path("/home/juanvalbuena287/.openclaw/agents")
    session_files = list(session_dir.rglob("*.json"))
    print(f"Found {len(session_files)} session JSON files")
    
    for session_file in session_files:
        try:
            session_content = read_text_file(session_file)
            # Try to parse as JSON to see if it's a session file
            try:
                session_json = json.loads(session_content)
                # Extract relevant info - for now capture whole content
                data.append({
                    "source_agent": "openclaw",
                    "category": "session",
                    "title": session_file.name,
                    "raw_content": session_content,
                    "metadata": {"file_path": str(session_file)}
                })
            except json.JSONDecodeError:
                # Not JSON, maybe log file, capture as text
                data.append({
                    "source_agent": "openclaw",
                    "category": "log",
                    "title": session_file.name,
                    "raw_content": session_content,
                    "metadata": {"file_path": str(session_file)}
                })
        except Exception as e:
            print(f"Error reading {session_file}: {e}")
    
    return data

def extract_hermes_data():
    data = []
    
    # Hermes workspace directory
    hermes_dir = Path("/home/juanvalbuena287/.openclaw/workspace-hermes")
    md_files = list(hermes_dir.rglob("*.md"))
    print(f"Found {len(md_files)} markdown files in Hermes workspace")
    
    for md_file in md_files:
        content = read_text_file(md_file)
        data.append({
            "source_agent": "hermes",
            "category": "documentation",
            "title": md_file.name,
            "raw_content": content,
            "metadata": {"file_path": str(md_file)}
        })
    
    # Also check for any JSON logs in hermes sessions
    sessions_dir = Path("/home/juanvalbuena287/.openclaw/agents/hermes/sessions")
    session_json_files = list(sessions_dir.rglob("*.json"))
    for session_file in session_json_files:
        try:
            content = read_text_file(session_file)
            data.append({
                "source_agent": "hermes",
                "category": "session",
                "title": session_file.name,
                "raw_content": content,
                "metadata": {"file_path": str(session_file)}
            })
        except Exception as e:
            print(f"Error reading {session_file}: {e}")
    
    return data

def extract_claude_data():
    data = []
    
    # claude_settings.json
    claude_path = Path("/home/juanvalbuena287/.openclaw/workspace/claude_settings.json")
    claude_content = read_text_file(claude_path)
    data.append({
        "source_agent": "claude",
        "category": "configuration",
        "title": "claude_settings",
        "raw_content": claude_content,
        "metadata": {"file_path": str(claude_path)}
    })
    
    # git log
    git_log = subprocess.check_output(["git", "log", "-n", "20", "--pretty=format:%h - %an, %ar : %s"], 
                                      cwd="/home/juanvalbuena287/.openclaw/workspace", text=True)
    data.append({
        "source_agent": "claude",
        "category": "git_history",
        "title": "git_commits",
        "raw_content": git_log,
        "metadata": {"repo_path": "/home/juanvalbuena287/.openclaw/workspace"}
    })
    
    return data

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
    print("Starting data extraction...")
    
    all_records = []
    
    # Extract data from each agent
    print("Extracting OpenClaw data...")
    all_records.extend(extract_openclaw_data())
    
    print("Extracting Hermes data...")
    all_records.extend(extract_hermes_data())
    
    print("Extracting Claude data...")
    all_records.extend(extract_claude_data())
    
    print(f"Total records to insert: {len(all_records)}")
    
    # Batch insertion
    batch_size = 10
    inserted_count = 0
    for i in range(0, len(all_records), batch_size):
        batch = all_records[i:i+batch_size]
        print(f"Inserting batch {i//batch_size + 1}, {len(batch)} records...")
        for record in batch:
            if insert_to_supabase(record):
                inserted_count += 1
        print(f"Batch {i//batch_size + 1} completed. Total inserted: {inserted_count}")
    
    # Validation query
    print("\nValidating migration...")
    validation_url = f"{SUPABASE_URL}/rest/v1/{TABLE_NAME}"
    validation_headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json"
    }
    resp = httpx.get(validation_url, headers=validation_headers, timeout=30.0)
    if resp.status_code == 200:
        # Count records
        count_resp = httpx.get(f"{validation_url}?select=count", headers=validation_headers, timeout=30.0)
        if resp.status_code == 200:
            count = resp.json().get("count", 0)
            print(f"✅ Migration successful! {count} records inserted into {TABLE_NAME}")
        else:
            print(f"❌ Validation failed: {resp.status_code}")
    else:
        print(f"❌ Validation request failed: {resp.status_code}")

if __name__ == "__main__":
    main()