from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, engine

def test_health():
    Base.metadata.create_all(bind=engine)
    client=TestClient(app)
    response=client.get("/api/health")
    assert response.status_code==200
    assert response.json()["status"]=="ok"
