import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_root():
    response = client.get("/api/v1")
    assert response.status_code == 200
    assert response.json() == {"message": "测试服务 - V1版本先不管"}