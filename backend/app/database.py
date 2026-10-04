from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

SQLITE_DATABASE_URL = "sqlite:///./app.db"


def create_database_engine(database_url: str | None = None):
    selected_url = (database_url or settings.database_url or SQLITE_DATABASE_URL).strip()
    if not selected_url:
        selected_url = SQLITE_DATABASE_URL

    connect_args = {}
    if selected_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}

    engine = create_engine(selected_url, connect_args=connect_args)

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return engine
    except Exception:
        if selected_url == SQLITE_DATABASE_URL:
            return engine

        fallback_engine = create_engine(SQLITE_DATABASE_URL, connect_args={"check_same_thread": False})
        with fallback_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return fallback_engine


engine = create_database_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
