"""SQLAlchemy engine/session configuration. Production must set DATABASE_URL explicitly."""
import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

class DatabaseSettings(BaseSettings):
    database_url: str = "sqlite:///./pionperkasa-dev.db"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = DatabaseSettings()
engine_options = {"pool_pre_ping": True}
if settings.database_url.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(settings.database_url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
