"""PionPerkasa API. Authentication is implemented; commerce/provisioning remain disabled until configured."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic_settings import BaseSettings, SettingsConfigDict
from .auth import router as auth_router


class Settings(BaseSettings):
    api_allowed_origins: str = "https://pionperkasa.my.id"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_allowed_origins.split(",") if origin.strip()]


settings = Settings()
app = FastAPI(title="PionPerkasa API", version="0.2.0", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)
app.include_router(auth_router)


@app.get("/health")
def health():
    return {"data": {"status": "ok", "service": "pionperkasa-api", "version": app.version}}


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
