"""Firebase / Firestore connection manager (REST + service account or Auth)."""

from __future__ import annotations

import json
import logging
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from app.config import BACKEND_ROOT, settings

logger = logging.getLogger(__name__)

FIRESTORE_SCOPE = "https://www.googleapis.com/auth/datastore"
BASE_URL = "https://firestore.googleapis.com/v1"
IDENTITY_URL = "https://identitytoolkit.googleapis.com/v1"
TOKEN_URL = "https://securetoken.googleapis.com/v1"
DEFAULT_CREDENTIALS_ENV = BACKEND_ROOT.parent / "connection_check" / ".env"


def _firestore_value_to_python(value: dict[str, Any]) -> Any:
    if "nullValue" in value:
        return None
    if "booleanValue" in value:
        return value["booleanValue"]
    if "integerValue" in value:
        return int(value["integerValue"])
    if "doubleValue" in value:
        return value["doubleValue"]
    if "stringValue" in value:
        return value["stringValue"]
    if "timestampValue" in value:
        return value["timestampValue"]
    if "arrayValue" in value:
        values = value["arrayValue"].get("values", [])
        return [_firestore_value_to_python(v) for v in values]
    if "mapValue" in value:
        fields = value["mapValue"].get("fields", {})
        return {k: _firestore_value_to_python(v) for k, v in fields.items()}
    return value


def _document_to_dict(document: dict[str, Any]) -> dict[str, Any]:
    fields = document.get("fields", {})
    doc_id = document.get("name", "").split("/")[-1]
    data = {k: _firestore_value_to_python(v) for k, v in fields.items()}
    return {"_id": doc_id, **data}


def _python_to_firestore_value(value: Any) -> dict[str, Any]:
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, (list, tuple)):
        return {
            "arrayValue": {"values": [_python_to_firestore_value(v) for v in value]}
        }
    if isinstance(value, dict):
        return {
            "mapValue": {
                "fields": {k: _python_to_firestore_value(v) for k, v in value.items()}
            }
        }
    return {"stringValue": str(value)}


def _python_to_firestore_fields(data: dict[str, Any]) -> dict[str, Any]:
    return {k: _python_to_firestore_value(v) for k, v in data.items()}


def _post_json(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post_form(url: str, fields: dict[str, str]) -> dict:
    data = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _format_auth_error(exc: urllib.error.HTTPError) -> str:
    raw = exc.read().decode("utf-8", errors="replace")
    try:
        payload = json.loads(raw)
        return payload.get("error", {}).get("message", raw)
    except json.JSONDecodeError:
        return raw


def _parse_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


def _credential_env_path() -> Path | None:
    raw = settings.firebase_credentials_env_path.strip()
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path if path.exists() else None
    return DEFAULT_CREDENTIALS_ENV if DEFAULT_CREDENTIALS_ENV.exists() else None


def _external_firebase_auth() -> dict[str, str]:
    path = _credential_env_path()
    if not path:
        return {}
    return _parse_env_file(path)


class FirebaseConnection:
    """Lazy Firestore REST client authenticated via service account or ID token."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._init_attempted = False
        self._available = False
        self._error: str | None = None
        self._access_token: str | None = None
        self._id_token: str | None = None
        self._refresh_token: str | None = None
        self._credentials: Any = None
        self._use_id_token_auth = False

    @property
    def enabled(self) -> bool:
        return settings.firebase_enabled

    @property
    def is_available(self) -> bool:
        if not self.enabled:
            return False
        self._ensure_client()
        return self._available

    @property
    def last_error(self) -> str | None:
        return self._error

    def _resolve_credentials_path(self) -> Path | None:
        raw = settings.firebase_service_account_path.strip()
        if not raw:
            return None
        path = Path(raw)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path if path.exists() else None

    def _api_key(self) -> str:
        key = settings.firebase_api_key.strip()
        if key:
            return key
        fallback = BACKEND_ROOT.parent / "connection_check" / "firebase_config.json"
        if fallback.exists():
            config = json.loads(fallback.read_text(encoding="utf-8"))
            return str(config.get("apiKey") or "")
        return ""

    def _refresh_id_token(self) -> str:
        external = _external_firebase_auth()
        refresh_token = (
            (self._refresh_token or settings.firebase_refresh_token or external.get("FIREBASE_REFRESH_TOKEN", ""))
            .strip()
        )
        api_key = self._api_key()
        if not refresh_token or not api_key:
            raise RuntimeError("Firebase refresh token or API key not configured")

        url = f"{TOKEN_URL}/token?key={api_key}"
        try:
            result = _post_form(
                url,
                {
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
            )
        except urllib.error.HTTPError as exc:
            raise RuntimeError(_format_auth_error(exc)) from exc

        id_token = result.get("id_token") or result.get("idToken")
        if not id_token:
            raise RuntimeError("Firebase token refresh returned no id_token")

        self._id_token = id_token
        new_refresh = result.get("refresh_token") or result.get("refreshToken")
        if new_refresh:
            self._refresh_token = new_refresh
        return id_token

    def _sign_in_with_password(self) -> str:
        external = _external_firebase_auth()
        email = (settings.firebase_email or external.get("FIREBASE_EMAIL", "")).strip()
        password = (settings.firebase_password or external.get("FIREBASE_PASSWORD", "")).strip()
        api_key = self._api_key()
        if not email or not password or not api_key:
            raise RuntimeError("Firebase email/password or API key not configured")

        url = f"{IDENTITY_URL}/accounts:signInWithPassword?key={api_key}"
        try:
            result = _post_json(
                url,
                {
                    "email": email,
                    "password": password,
                    "returnSecureToken": True,
                },
            )
        except urllib.error.HTTPError as exc:
            raise RuntimeError(_format_auth_error(exc)) from exc

        id_token = result.get("idToken")
        if not id_token:
            raise RuntimeError("Firebase sign-in returned no idToken")

        self._id_token = id_token
        refresh_token = result.get("refreshToken")
        if refresh_token:
            self._refresh_token = refresh_token
        return id_token

    def _ensure_id_token(self) -> str:
        if self._id_token:
            return self._id_token

        external = _external_firebase_auth()
        refresh_token = (settings.firebase_refresh_token or external.get("FIREBASE_REFRESH_TOKEN", "")).strip()
        if refresh_token:
            self._refresh_token = refresh_token
            try:
                return self._refresh_id_token()
            except RuntimeError:
                logger.warning("Firebase refresh token failed; trying email/password sign-in")

        email = (settings.firebase_email or external.get("FIREBASE_EMAIL", "")).strip()
        password = (settings.firebase_password or external.get("FIREBASE_PASSWORD", "")).strip()
        if email and password:
            return self._sign_in_with_password()

        static = (settings.firebase_id_token or external.get("FIREBASE_ID_TOKEN", "")).strip()
        if static:
            self._id_token = static
            return static

        raise RuntimeError("No valid Firebase ID token available")

    def _ensure_client(self) -> None:
        if self._init_attempted:
            return
        with self._lock:
            if self._init_attempted:
                return
            self._init_attempted = True
            try:
                self._initialize()
                self._available = True
                logger.info(
                    "Firebase Firestore REST connected (project=%s)",
                    settings.firebase_project_id,
                )
            except Exception as exc:
                self._available = False
                self._error = str(exc)
                logger.warning("Firebase Firestore unavailable: %s", exc)

    def _initialize(self) -> None:
        cred_path = self._resolve_credentials_path()
        if cred_path:
            from google.oauth2 import service_account

            self._credentials = service_account.Credentials.from_service_account_file(
                str(cred_path),
                scopes=[FIRESTORE_SCOPE],
            )
            return

        if settings.firebase_service_account_json.strip():
            from google.oauth2 import service_account

            info = json.loads(settings.firebase_service_account_json)
            self._credentials = service_account.Credentials.from_service_account_info(
                info,
                scopes=[FIRESTORE_SCOPE],
            )
            return

        has_auth = any(
            [
                settings.firebase_refresh_token.strip(),
                settings.firebase_email.strip() and settings.firebase_password.strip(),
                settings.firebase_id_token.strip(),
                _external_firebase_auth().get("FIREBASE_REFRESH_TOKEN"),
                _external_firebase_auth().get("FIREBASE_EMAIL")
                and _external_firebase_auth().get("FIREBASE_PASSWORD"),
                _external_firebase_auth().get("FIREBASE_ID_TOKEN"),
            ]
        )
        if has_auth:
            self._use_id_token_auth = True
            self._ensure_id_token()
            return

        raise RuntimeError(
            "Firebase credentials not configured. Set FIREBASE_SERVICE_ACCOUNT_PATH, "
            "FIREBASE_SERVICE_ACCOUNT_JSON, FIREBASE_REFRESH_TOKEN, "
            "FIREBASE_EMAIL/FIREBASE_PASSWORD, or FIREBASE_ID_TOKEN in backend/.env"
        )

    def _auth_headers(self) -> dict[str, str]:
        if self._use_id_token_auth:
            token = self._ensure_id_token()
            return {"Authorization": f"Bearer {token}"}

        if self._credentials is not None:
            from google.auth.transport.requests import Request

            if not self._credentials.valid:
                self._credentials.refresh(Request())
            token = self._credentials.token
            if not token:
                raise RuntimeError("Failed to obtain Firebase access token")
            return {"Authorization": f"Bearer {token}"}

        raise RuntimeError("Firebase auth is not initialized")

    def _request(self, method: str, url: str, body: dict | None = None) -> dict[str, Any]:
        headers = {"Content-Type": "application/json", **self._auth_headers()}
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403) and self._use_id_token_auth:
                self._id_token = None
                headers = {"Content-Type": "application/json", **self._auth_headers()}
                req = urllib.request.Request(url, data=data, headers=headers, method=method)
                try:
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        raw = resp.read().decode("utf-8")
                        return json.loads(raw) if raw else {}
                except urllib.error.HTTPError as retry_exc:
                    raw = retry_exc.read().decode("utf-8", errors="replace")
                    try:
                        payload = json.loads(raw)
                    except json.JSONDecodeError:
                        payload = {"message": raw}
                    message = payload.get("error", {}).get("message", raw)
                    raise RuntimeError(f"Firestore HTTP {retry_exc.code}: {message}") from retry_exc

            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"message": raw}
            message = payload.get("error", {}).get("message", raw)
            raise RuntimeError(f"Firestore HTTP {exc.code}: {message}") from exc

    def query_equal(
        self,
        collection_id: str,
        field_path: str,
        value: str,
        *,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        self._ensure_client()
        if not self._available:
            raise RuntimeError(self._error or "Firebase is not available")

        parent = (
            f"projects/{settings.firebase_project_id}/databases/(default)/documents"
        )
        url = f"{BASE_URL}/{parent}:runQuery"
        body = {
            "structuredQuery": {
                "from": [{"collectionId": collection_id}],
                "where": {
                    "fieldFilter": {
                        "field": {"fieldPath": field_path},
                        "op": "EQUAL",
                        "value": {"stringValue": value},
                    }
                },
                "limit": limit,
            }
        }
        payload = self._request("POST", url, body)
        documents: list[dict[str, Any]] = []
        for row in payload if isinstance(payload, list) else []:
            doc = row.get("document")
            if doc:
                documents.append(_document_to_dict(doc))
        return documents

    def create_document(
        self,
        collection_id: str,
        data: dict[str, Any],
        *,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a document in a Firestore collection via the REST API."""
        self._ensure_client()
        if not self._available:
            raise RuntimeError(self._error or "Firebase is not available")

        parent = (
            f"projects/{settings.firebase_project_id}/databases/(default)/documents"
        )
        url = f"{BASE_URL}/{parent}/{collection_id}"
        if document_id:
            url = f"{url}?documentId={urllib.parse.quote(document_id)}"

        body = {"fields": _python_to_firestore_fields(data)}
        payload = self._request("POST", url, body)
        return _document_to_dict(payload) if payload else {}

    def get_document(
        self,
        collection_id: str,
        document_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a single document by id, or None if it does not exist."""
        self._ensure_client()
        if not self._available:
            raise RuntimeError(self._error or "Firebase is not available")

        parent = (
            f"projects/{settings.firebase_project_id}/databases/(default)/documents"
        )
        url = f"{BASE_URL}/{parent}/{collection_id}/{urllib.parse.quote(document_id)}"
        try:
            payload = self._request("GET", url)
        except RuntimeError as exc:
            if "HTTP 404" in str(exc):
                return None
            raise
        return _document_to_dict(payload) if payload else None

    def set_document(
        self,
        collection_id: str,
        document_id: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Upsert a document by id (PATCH). Creates it if missing."""
        self._ensure_client()
        if not self._available:
            raise RuntimeError(self._error or "Firebase is not available")

        parent = (
            f"projects/{settings.firebase_project_id}/databases/(default)/documents"
        )
        url = f"{BASE_URL}/{parent}/{collection_id}/{urllib.parse.quote(document_id)}"
        body = {"fields": _python_to_firestore_fields(data)}
        payload = self._request("PATCH", url, body)
        return _document_to_dict(payload) if payload else {}

    def append_to_array(
        self,
        collection_id: str,
        document_id: str,
        *,
        set_fields: dict[str, Any],
        array_field: str,
        elements: list[Any],
    ) -> None:
        """Upsert a document and append elements to an array field in one write.

        Uses a Firestore commit with an ``appendMissingElements`` (arrayUnion)
        transform so no prior read is required. ``set_fields`` are written via an
        update mask so other fields (including the array) are preserved.
        """
        self._ensure_client()
        if not self._available:
            raise RuntimeError(self._error or "Firebase is not available")

        project = settings.firebase_project_id
        parent = f"projects/{project}/databases/(default)/documents"
        name = f"{parent}/{collection_id}/{document_id}"
        url = f"{BASE_URL}/{parent}:commit"

        write: dict[str, Any] = {
            "update": {
                "name": name,
                "fields": _python_to_firestore_fields(set_fields),
            },
            "updateMask": {"fieldPaths": list(set_fields.keys())},
            "updateTransforms": [
                {
                    "fieldPath": array_field,
                    "appendMissingElements": {
                        "values": [_python_to_firestore_value(e) for e in elements]
                    },
                }
            ],
        }
        self._request("POST", url, {"writes": [write]})


firebase_connection = FirebaseConnection()
