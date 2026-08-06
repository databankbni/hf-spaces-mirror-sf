import os
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

DEFAULTS = {
    "port": 8000,
    "workers": 1,
    "debug": False,
    "log_level": "info",
    "api_key": "default-secret-000"
}

def load_yaml_config():
    try:
        with open("config.development.yaml", "r") as f:
            return yaml.safe_load(f) or {}
    except FileNotFoundError:
        return {}

def load_dotenv():
    env_config = {}
    try:
        with open(".env", "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    env_config[key.strip()] = value.strip()
    except FileNotFoundError:
        pass
    return env_config

def load_os_env():
    os_config = {}
    for key, value in os.environ.items():
        if key.startswith("APP_"):
            clean_key = key[4:].lower()
            os_config[clean_key] = value
    return os_config

def coerce_value(key, value):
    if key in ("port", "workers"):
        return int(value)
    if key == "debug":
        return str(value).lower() in ("true", "1", "yes", "on")
    return str(value)

def resolve_aliases(config):
    if "num_workers" in config:
        config["workers"] = config.pop("num_workers")
    return config

def merge_configs(cli_overrides=None):
    config = dict(DEFAULTS)
    config.update(load_yaml_config())
    
    dotenv_config = load_dotenv()
    for key, value in dotenv_config.items():
        clean_key = key[4:] if key.startswith("APP_") else key
        config[clean_key.lower()] = value
    
    config.update(load_os_env())
    config = resolve_aliases(config)
    
    for key in list(config.keys()):
        config[key] = coerce_value(key, config[key])
    
    if cli_overrides:
        for key, value in cli_overrides.items():
            config[key] = coerce_value(key, value)
    
    return config

@app.get("/effective-config")
async def effective_config(request: Request):
    cli_overrides = {}
    for key, value in request.query_params.multi_items():
        if key == "set" and "=" in value:
            k, v = value.split("=", 1)
            cli_overrides[k] = v
    
    config = merge_configs(cli_overrides)
    config["api_key"] = "****"
    return JSONResponse(content=config)
    