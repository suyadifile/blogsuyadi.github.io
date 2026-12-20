"""Shared isolation for API tests: bind each test module's own test DB per test."""
import os
os.environ.setdefault("RATE_LIMIT_HMAC_KEY", "ci-only-test-secret-not-for-production")

import pytest

from app.database import get_db
from app.main import app
from app.models import Base


@pytest.fixture(autouse=True)
def isolated_module_database(request):
    # Each legacy test module declares its own engine/session factory. Bind that
    # module's factory only while its test runs; never leave import-time global
    # dependency overrides pointing at another module's database.
    module = request.module
    factory = getattr(module, "TestingSessionLocal", None) or getattr(module, "SessionLocal", None)
    engine = getattr(module, "engine", None)
    if factory is None or engine is None:
        yield
        return

    Base.metadata.create_all(engine)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db
    try:
        with factory() as db:
            for table in reversed(Base.metadata.sorted_tables):
                db.execute(table.delete())
            db.commit()
        yield
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
