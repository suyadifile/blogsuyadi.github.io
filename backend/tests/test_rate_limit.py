import os
os.environ.setdefault("DATABASE_URL", "sqlite:///./pytest-rate-limit-fallback.db")
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app.models import Base
from app.main import app, settings

settings.api_allowed_origins = "http://testserver"
engine=create_engine("sqlite:///./ci-rate-limit-tests.db",connect_args={"check_same_thread":False})
TestingSessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
client=TestClient(app)

def test_member_login_rate_limit_returns_429_and_retry_after():
    Base.metadata.create_all(engine)
    with TestingSessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    client.cookies.clear()
    for _ in range(10):
        response=client.post("/api/auth/login",json={"email":"missing@example.test","password":"WrongPassword_123"})
        assert response.status_code==401
    blocked=client.post("/api/auth/login",json={"email":"missing@example.test","password":"WrongPassword_123"})
    assert blocked.status_code==429
    assert blocked.json()["detail"]["code"]=="RATE_LIMITED"
    assert int(blocked.headers["Retry-After"])>0
