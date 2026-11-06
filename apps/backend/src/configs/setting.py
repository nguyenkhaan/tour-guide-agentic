from dataclasses import dataclass
from os import getenv

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    jwt_secret: str | None
    jwt_algorithm: str
    cors_allowed_origins: tuple[str, ...]
    database_url: str | None
    qdrant_url: str | None
    qdrant_api_key: str | None


def get_settings() -> Settings:
    origins = tuple(
        origin.strip()
        for origin in getenv(
            "CORS_ALLOWED_ORIGINS", "http://localhost:8081,http://localhost:19006"
        ).split(",")
        if origin.strip()
    )
    return Settings(
        jwt_secret=getenv("JWT_SECRET"),
        jwt_algorithm=getenv("JWT_ALGORITHM", "HS256"),
        cors_allowed_origins=origins,
        database_url=getenv("DATABASE_URL") or None,
        qdrant_url=getenv("QDRANT_URL") or None,
        qdrant_api_key=getenv("QDRANT_API_KEY") or None,
    )
