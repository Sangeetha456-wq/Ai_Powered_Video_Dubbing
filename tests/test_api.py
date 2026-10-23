import io
import pytest
from app import create_app
from config import Config

@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

def test_api_languages(client):
    res = client.get("/api/languages")
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert "hi" in data["languages"]
    assert "kn" in data["languages"]
    assert "ta" in data["languages"]

def test_api_system_health(client):
    res = client.get("/api/system/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] in ("healthy", "warning")
    assert data["ffmpeg"]["available"] is True

def test_upload_invalid_file_extension(client):
    data = {
        "video": (io.BytesIO(b"fake text content"), "document.txt"),
        "target_language": "hi"
    }
    res = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert res.status_code == 400
    json_data = res.get_json()
    assert json_data["success"] is False
    assert "Unsupported format" in json_data["error"]

def test_upload_empty_file(client):
    data = {
        "video": (io.BytesIO(b""), "empty.mp4"),
        "target_language": "hi"
    }
    res = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert res.status_code == 400
