"""PionPerkasa API. Authentication is implemented; commerce/provisioning remain disabled until configured."""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic_settings import BaseSettings, SettingsConfigDict\nfrom .auth import router as auth_router


class Settings(BaseSettings):
    api_allowed_origins: str = "https://pionperkasa.my.id"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_allowed_origins.split(",") if origin.strip()]


settings = Settings()
app = FastAPI(title="PionPerkasa API", version="0.1.0", docs_url=None, redoc_url=None)
app.include_router(auth_router)\n\napp.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)


@app.get("/health")
def health():
    return {"data": {"status": "ok", "service": "pionperkasa-api", "version": app.version}}


@app.get("/api/public/catalog")
def public_catalog():
    # Empty catalog until product/pricing rules are approved and stored server-side.
    return {"data": [], "meta": {"count": 0, "configured": False}}


@app.get("/api/auth/session")
def member_session():
    # Fail closed: no auth/session implementation exists yet.
    return {"data": {"authenticated": False}}


@app.post("/api/auth/login")
@app.post("/api/auth/register")
@app.post("/api/auth/verify-email")
@app.post("/api/auth/recovery")
@app.post("/api/auth/logout")
def auth_not_ready(request: Request):
    return JSONResponse(
        status_code=501,
        content={"error": {"code": "AUTH_NOT_IMPLEMENTED", "message": "Autentikasi belum diaktifkan. Endpoint ini masih tahap scaffold."}},
    )


@app.get("/api/{path:path}")
def protected_routes_not_ready(path: str):
    return JSONResponse(
        status_code=501,
        content={"error": {"code": "API_NOT_IMPLEMENTED", "message": "Endpoint ini belum tersedia."}},
    )
