import pytest
from fastapi.testclient import TestClient
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../web')))
from main import app

client = TestClient(app)

def test_admin_stats_unauthenticated():
    response = client.get("/api/admin/stats")
    # Admin stats should be protected
    assert response.status_code in (401, 403, 307)

def test_proxy_invalid_engine():
    # Attempt to proxy to a non-existent path that shouldn't be handled by the main proxy route or will return 502/404
    response = client.get("/api/invalid_path_test")
    # Depends on how the proxy handles unknown paths
    assert response.status_code in (404, 500, 502)

def test_player_route():
    response = client.get("/player/12345", follow_redirects=False)
    # The /player/{id} route serves player_hub.html content directly
    assert response.status_code == 200
    assert "player_hub" in response.text or "<html" in response.text
