import pytest
from fastapi.testclient import TestClient
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../web')))
from main import app

client = TestClient(app)

def test_login_success():
    response = client.post("/api/auth/login", json={"username": "salva", "password": "admin"})
    assert response.status_code == 200
    assert response.json() == {"success": True}

def test_login_failure():
    response = client.post("/api/auth/login", json={"username": "wronguser", "password": "wrongpassword"})
    assert response.status_code == 401

def test_logout():
    response = client.post("/api/auth/logout")
    assert response.status_code == 200
    assert response.json() == {"success": True}

def test_auth_me_unauthenticated():
    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json().get("authenticated") is False
