import os
from dataclasses import dataclass

from dotenv import load_dotenv

from src.agentic.tools.retrieve_knowledge.hybrid import get_retrieval_mode

load_dotenv()


@dataclass(frozen=True)
class Settings:
    access_secret: str | None
    refresh_secret: str | None
    jwt_algorithm: str
    cors_allowed_origins: tuple[str, ...]
    database_url: str | None
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection_name: str = "narration_uc03_v1"
    qdrant_collection_version: str = "v1"
    rag_retrieval_mode: str = "dense"
    test_database_url: str | None = None
    test_db_schema: str = "integration_test"
    app_env: str = "development"
    storage_provider: str = "minio"
    storage_endpoint_url: str = "http://localhost:9000"
    storage_access_key: str = "minioadmin"
    storage_secret_key: str = "minioadmin123"
    storage_bucket_name: str = "tour-guide-media"
    storage_region: str = "us-east-1"
    storage_public_url_prefix: str = "http://localhost:9000/tour-guide-media"
    google_maps_api_key: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_security: str | None = None
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None


class _NoArg:
    pass


NO_ARG = _NoArg()


def get_env_var(key: str, default: str | _NoArg = NO_ARG) -> str:
    """Return an environment value or raise when a required value is absent."""
    value = os.getenv(key)
    if value is not None:
        return value

    if isinstance(default, _NoArg):
        raise KeyError(f"Environment variable {key} is missing")

    return default


def get_positive_int_env(key: str, default: int) -> int:
    """Return a positive integer environment value or its positive default."""
    raw_value = get_env_var(key, str(default))

    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"Environment variable {key} must be an integer") from error
    if value <= 0:
        raise ValueError(f"Environment variable {key} must be greater than zero")
    return value


def get_non_negative_int_env(key: str, default: int) -> int:
    """Return a non-negative integer environment value or its default."""
    raw_value = get_env_var(key, str(default))

    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"Environment variable {key} must be an integer") from error

    if value < 0:
        raise ValueError(f"Environment variable {key} must be greater than or equal to zero")

    return value


def get_optional_positive_int_env(key: str) -> int | None:
    """Return a positive integer environment value, or None when it is unset or blank."""
    raw_value = os.getenv(key, "").strip()
    if not raw_value:
        return None

    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"Environment variable {key} must be an integer") from error
    if value <= 0:
        raise ValueError(f"Environment variable {key} must be greater than zero")
    return value


def get_float_env(key: str, default: float) -> float:
    """Return a floating-point environment value or its default."""
    raw_value = get_env_var(key, str(default))

    try:
        value = float(raw_value)
    except ValueError as error:
        raise ValueError(f"Environment variable {key} must be a number") from error

    return value


def get_csv_env(key: str, default: str) -> tuple[str, ...]:
    """Return comma-separated environment values as a tuple."""
    value = get_env_var(key, default)

    return tuple(item.strip() for item in value.split(",") if item.strip())


# Application
APP_ENV: str = get_env_var(
    "APP_ENV",
    get_env_var("ENVIRONMENT", "development"),
)
# JWT: access and refresh tokens are signed with separate secrets.
ACCESS_SECRET: str | None = os.getenv("ACCESS_SECRET") or None
REFRESH_SECRET: str | None = os.getenv("REFRESH_SECRET") or None
JWT_ALGORITHM: str = get_env_var("JWT_ALGORITHM", "HS256")
# CORS
CORS_ALLOWED_ORIGINS: tuple[str, ...] = get_csv_env(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:8081,http://localhost:19006,http://localhost:5173,http://127.0.0.1:5173",
)
# Database
DATABASE_URL: str | None = os.getenv("DATABASE_URL") or None
TEST_DATABASE_URL: str | None = os.getenv("TEST_DATABASE_URL") or None
TEST_DB_SCHEMA: str = get_env_var(
    "TEST_DB_SCHEMA",
    "integration_test",
)
# Qdrant
QDRANT_URL: str | None = os.getenv("QDRANT_URL") or None
QDRANT_API_KEY: str | None = os.getenv("QDRANT_API_KEY") or None
QDRANT_COLLECTION_NAME: str = get_env_var("QDRANT_COLLECTION_NAME", "narration_uc03_v1")
QDRANT_COLLECTION_VERSION: str = get_env_var("QDRANT_COLLECTION_VERSION", "v1")

# Routing (Google Routes primary + openrouteservice fallback); optional — missing keys fall back
# to the sourced travel matrix, otherwise travel legs stay unverified.
GOOGLE_MAPS_API_KEY: str | None = os.getenv("GOOGLE_MAPS_API_KEY") or None
# OPENROUTESERVICE_API_KEY is the legacy name.
ORS_API_KEY: str | None = os.getenv("ORS_API_KEY") or os.getenv("OPENROUTESERVICE_API_KEY") or None

# Agent / LLM
AGENT_MODEL_PROVIDER: str = get_env_var(
    "AGENT_MODEL_PROVIDER",
    "openrouter",
)
AGENT_MODEL: str = get_env_var(
    "AGENT_MODEL",
    "openrouter/free",
)
AGENT_API_KEY: str = get_env_var(
    "AGENT_API_KEY",
    "",
)

AGENT_TIMEOUT_MS: int = get_positive_int_env(
    "AGENT_TIMEOUT_MS",
    10_000,
)

AGENT_MAX_RETRIES: int = get_non_negative_int_env(
    "AGENT_MAX_RETRIES",
    1,
)
AGENT_TEMPERATURE: float = get_float_env(
    "AGENT_TEMPERATURE",
    0.0,
)
AGENT_MAX_OUTPUT_TOKENS: int = get_positive_int_env(
    "AGENT_MAX_OUTPUT_TOKENS",
    1024,
)
AGENT_CONTEXT_WINDOW_TOKENS: int | None = get_optional_positive_int_env(
    "AGENT_CONTEXT_WINDOW_TOKENS",
)

SUPPORTED_PROVIDERS: frozenset[str] = frozenset(
    provider.strip().lower()
    for provider in get_env_var("SUPPORTED_PROVIDERS").split(",")
    if provider.strip()
)


# Storage (MinIO / S3)
STORAGE_PROVIDER: str = get_env_var("STORAGE_PROVIDER", "minio")
STORAGE_ENDPOINT_URL: str = get_env_var("STORAGE_ENDPOINT_URL", "http://localhost:9000")
STORAGE_ACCESS_KEY: str = get_env_var("STORAGE_ACCESS_KEY", "minioadmin")
STORAGE_SECRET_KEY: str = get_env_var("STORAGE_SECRET_KEY", "minioadmin123")
STORAGE_BUCKET_NAME: str = get_env_var("STORAGE_BUCKET_NAME", "tour-guide-media")
STORAGE_REGION: str = get_env_var("STORAGE_REGION", "us-east-1")
STORAGE_PUBLIC_URL_PREFIX: str = get_env_var(
    "STORAGE_PUBLIC_URL_PREFIX", "http://localhost:9000/tour-guide-media"
)


def get_settings() -> Settings:
    return Settings(
        access_secret=os.getenv("ACCESS_SECRET") or None,
        refresh_secret=os.getenv("REFRESH_SECRET") or None,
        jwt_algorithm=get_env_var("JWT_ALGORITHM", "HS256"),
        cors_allowed_origins=get_csv_env(
            "CORS_ALLOWED_ORIGINS",
            "http://localhost:8081,http://localhost:19006,http://localhost:5173,http://127.0.0.1:5173",
        ),
        database_url=os.getenv("DATABASE_URL") or None,
        test_database_url=os.getenv("TEST_DATABASE_URL") or None,
        test_db_schema=get_env_var("TEST_DB_SCHEMA", "integration_test"),
        qdrant_url=os.getenv("QDRANT_URL") or None,
        qdrant_api_key=os.getenv("QDRANT_API_KEY") or None,
        qdrant_collection_name=get_env_var("QDRANT_COLLECTION_NAME", "narration_uc03_v1"),
        qdrant_collection_version=get_env_var("QDRANT_COLLECTION_VERSION", "v1"),
        rag_retrieval_mode=get_retrieval_mode(),
        app_env=os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or "development",
        storage_provider=get_env_var("STORAGE_PROVIDER", "minio"),
        storage_endpoint_url=get_env_var("STORAGE_ENDPOINT_URL", "http://localhost:9000"),
        storage_access_key=get_env_var("STORAGE_ACCESS_KEY", "minioadmin"),
        storage_secret_key=get_env_var("STORAGE_SECRET_KEY", "minioadmin123"),
        storage_bucket_name=get_env_var("STORAGE_BUCKET_NAME", "tour-guide-media"),
        storage_region=get_env_var("STORAGE_REGION", "us-east-1"),
        storage_public_url_prefix=get_env_var(
            "STORAGE_PUBLIC_URL_PREFIX", "http://localhost:9000/tour-guide-media"
        ),
        google_maps_api_key=os.getenv("GOOGLE_MAPS_API_KEY") or None,
        smtp_host=os.getenv("SMTP_HOST") or None,
        smtp_port=get_optional_positive_int_env("SMTP_PORT"),
        smtp_security=os.getenv("SMTP_SECURITY") or None,
        smtp_username=os.getenv("SMTP_USERNAME") or None,
        smtp_password=os.getenv("SMTP_PASSWORD") or None,
        smtp_from=os.getenv("SMTP_FROM") or None,
    )
