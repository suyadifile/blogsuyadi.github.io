"""PionPerkasa API. Authentication is implemented; commerce/provisioning remain disabled until configured."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import text
from .database import engine
from .auth import router as auth_router
from .payments import router as payments_router
from .topups import router as topups_router


class Settings(BaseSettings):
    api_allowed_origins: str = "https://pionperkasa.my.id"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_allowed_origins.split(",") if origin.strip()]


settings = Settings()
app = FastAPI(title="PionPerkasa API", version="0.2.1", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)
app.include_router(auth_router)
app.include_router(payments_router)
app.include_router(topups_router)


@app.exception_handler(HTTPException)
async def api_http_error(request, exc):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": detail}, headers=exc.headers)


@app.get("/health")
def health():
    return {"data": {"status": "ok", "service": "pionperkasa-api", "version": app.version}}


@app.get("/health/ready")
def readiness():
    try:
        with engine.connect() as connection: connection.execute(text("SELECT 1"))
        return {"data":{"status":"ready","database":"reachable"}}
    except Exception:
        return JSONResponse(status_code=503,content={"error":{"code":"DATABASE_UNAVAILABLE","message":"Database belum siap."}})


@app.get("/api/public/catalog")
def public_catalog():
    # Empty catalog until product/pricing rules are approved and stored server-side.
    return {"data": [], "meta": {"count": 0, "configured": False}}


@app.get("/api/{path:path}")
def protected_routes_not_ready(path: str):
    return JSONResponse(
        status_code=501,
        content={"error": {"code": "API_NOT_IMPLEMENTED", "message": "Endpoint ini belum tersedia."}},
    )
