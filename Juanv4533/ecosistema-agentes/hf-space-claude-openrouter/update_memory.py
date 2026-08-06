#!/usr/bin/env python3
"""
Script para actualizar la memoria compartida del equipo.
Uso desde dentro del container:
  python3 update_memory.py log "mensaje de actividad"
  python3 update_memory.py result '{"task_id": "xxx", "content": "resultado"}'
  python3 update_memory.py context '{"key": "value"}'
"""
import json
import sys
from datetime import datetime

MEMORY_PATH = "/app/shared-memory.json"

def load_memory():
    try:
        with open(MEMORY_PATH, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"context": {}, "tasks": [], "results": [], "log": []}

def save_memory(mem):
    with open(MEMORY_PATH, "w") as f:
        json.dump(mem, f, indent=2, ensure_ascii=False)

def main():
    if len(sys.argv) < 3:
        print("Uso: python3 update_memory.py [log|result|context|task] <json_or_text>")
        sys.exit(1)

    action = sys.argv[1]
    content = sys.argv[2]
    now = datetime.utcnow().isoformat() + "Z"
    mem = load_memory()

    if action == "log":
        mem["log"].append({
            "timestamp": now,
            "agent": "hermes",
            "action": "log",
            "message": content
        })
        if len(mem["log"]) > 100:
            mem["log"] = mem["log"][-100:]
        print(f"Log agregado: {content[:80]}")

    elif action == "result":
        try:
            result = json.loads(content) if content.startswith("{") else {"content": content}
        except json.JSONDecodeError:
            result = {"content": content}
        result["timestamp"] = now
        mem["results"].append(result)
        print(f"Resultado agregado: {result.get('content', '')[:80]}")

    elif action == "context":
        try:
            ctx = json.loads(content)
            mem["context"].update(ctx)
            print(f"Contexto actualizado: {list(ctx.keys())}")
        except json.JSONDecodeError:
            print("ERROR: context debe ser JSON válido")
            sys.exit(1)

    elif action == "task":
        try:
            task = json.loads(content) if content.startswith("{") else {"description": content}
            task["timestamp"] = now
            mem["tasks"].append(task)
            print(f"Tarea agregada: {task.get('description', '')[:80]}")
        except json.JSONDecodeError:
            print("ERROR: task debe ser JSON válido")
            sys.exit(1)

    else:
        print(f"Acción desconocida: {action}")
        sys.exit(1)

    save_memory(mem)

if __name__ == "__main__":
    main()
