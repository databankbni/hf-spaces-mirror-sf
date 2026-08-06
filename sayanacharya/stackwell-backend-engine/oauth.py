import os
import httpx
import logging
from urllib.parse import urlencode

logger = logging.getLogger("stackwell-backend.oauth")

REDIRECT_URI = os.getenv("OAUTH_REDIRECT_URI", "https://stackwellautomation.online/callback")

XERO_CLIENT_ID = os.getenv("XERO_CLIENT_ID", "")
XERO_CLIENT_SECRET = os.getenv("XERO_CLIENT_SECRET", "")
QB_CLIENT_ID = os.getenv("QUICKBOOKS_CLIENT_ID", "")
QB_CLIENT_SECRET = os.getenv("QUICKBOOKS_CLIENT_SECRET", "")
ZOHO_CLIENT_ID = os.getenv("ZOHO_CLIENT_ID", "")
ZOHO_CLIENT_SECRET = os.getenv("ZOHO_CLIENT_SECRET", "")
NETSUITE_CLIENT_ID = os.getenv("NETSUITE_CLIENT_ID", "")
NETSUITE_CLIENT_SECRET = os.getenv("NETSUITE_CLIENT_SECRET", "")

PROVIDER_CONFIGS = {
    "xero": {
        "auth_url": "https://login.xero.com/identity/connect/authorize",
        "token_url": "https://identity.xero.com/connect/token",
        "scopes": "openid profile email accounting.transactions accounting.contacts offline_access",
        "client_id": XERO_CLIENT_ID,
        "client_secret": XERO_CLIENT_SECRET,
    },
    "quickbooks": {
        "auth_url": "https://appcenter.intuit.com/connect/oauth2",
        "token_url": "https://oauth.platform.intuit.com/oauth2/v1.0/tokens/bearer",
        "scopes": "com.intuit.quickbooks.accounting openid profile email",
        "client_id": QB_CLIENT_ID,
        "client_secret": QB_CLIENT_SECRET,
    },
    "zoho-books": {
        "auth_url": "https://accounts.zoho.com/oauth/v2/auth",
        "token_url": "https://accounts.zoho.com/oauth/v2/token",
        "scopes": "ZohoBooks.fullaccess.all",
        "client_id": ZOHO_CLIENT_ID,
        "client_secret": ZOHO_CLIENT_SECRET,
    },
    "netsuite": {
        "auth_url": "https://{account_id}.app.netsuite.com/app/login/oauth2/authorize.nl",
        "token_url": "https://{account_id}.suitetalk.api.netsuite.com/services/rest/auth/oauth2/v1/token",
        "scopes": "rest_webservices",
        "client_id": NETSUITE_CLIENT_ID,
        "client_secret": NETSUITE_CLIENT_SECRET,
    },
}


def _config_ok(cfg: dict) -> bool:
    return bool(cfg["client_id"] and cfg["client_secret"])


def get_authorization_url(provider: str, state: str, account_id: str = None) -> str:
    cfg = PROVIDER_CONFIGS.get(provider)
    if not cfg:
        raise ValueError(f"Unknown provider: {provider}")
    if not _config_ok(cfg):
        raise ValueError(f"{provider} OAuth not configured — set client ID and secret")
    auth_url = cfg["auth_url"]
    if "{account_id}" in auth_url:
        if not account_id:
            raise ValueError(f"account_id required for {provider} OAuth")
        auth_url = auth_url.replace("{account_id}", account_id)
    params = {
        "response_type": "code",
        "client_id": cfg["client_id"],
        "redirect_uri": REDIRECT_URI,
        "scope": cfg["scopes"],
        "state": state,
    }
    if provider == "zoho-books":
        params["access_type"] = "offline"
    if provider == "netsuite":
        params["prompt"] = "login"
    return f"{auth_url}?{urlencode(params)}"


async def exchange_code(provider: str, code: str, account_id: str = None) -> dict:
    cfg = PROVIDER_CONFIGS.get(provider)
    if not cfg:
        raise ValueError(f"Unknown provider: {provider}")
    if not _config_ok(cfg):
        raise ValueError(f"{provider} OAuth not configured")
    token_url = cfg["token_url"]
    if "{account_id}" in token_url:
        if not account_id:
            raise ValueError(f"account_id required for {provider} token exchange")
        token_url = token_url.replace("{account_id}", account_id)
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
    }
    auth = None
    if provider == "xero":
        auth = (cfg["client_id"], cfg["client_secret"])
        data.pop("client_id")
        data.pop("client_secret")
    headers = {"Accept": "application/json"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        if auth:
            resp = await client.post(token_url, data=data, headers=headers, auth=auth)
        else:
            resp = await client.post(token_url, data=data, headers=headers)
    if resp.status_code >= 400:
        logger.error(f"Token exchange failed for {provider}: {resp.status_code} {resp.text}")
        resp.raise_for_status()
    return resp.json()
