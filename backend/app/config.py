import os
from datetime import timedelta


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes"}


def load_config() -> dict:
    env = os.getenv("APP_ENV", "production")
    if env not in {"development", "test", "production"}:
        raise RuntimeError("APP_ENV must be development, test or production")
    secret = os.getenv("SECRET_KEY", "")
    jwt_secret = os.getenv("JWT_SECRET_KEY", "")
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required")
    for name, value in (("SECRET_KEY", secret), ("JWT_SECRET_KEY", jwt_secret)):
        if len(value) < 32 or value.startswith("change-me"):
            raise RuntimeError(f"{name} must be set to a random value of at least 32 characters")
    return {
        "APP_ENV": env,
        "MOCK_MAIL_LOG_TOKENS": _bool("MOCK_MAIL_LOG_TOKENS"),
        "SESSION_MAX_DAYS": int(os.getenv("SESSION_MAX_DAYS") or 7),
        "SECRET_KEY": secret,
        "JWT_SECRET_KEY": jwt_secret,
        "SQLALCHEMY_DATABASE_URI": database_url,
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True},
        "JWT_TOKEN_LOCATION": ["headers", "cookies"],
        "JWT_ACCESS_TOKEN_EXPIRES": timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "15"))),
        "JWT_REFRESH_TOKEN_EXPIRES": timedelta(days=int(os.getenv("REFRESH_TOKEN_DAYS", "7"))),
        "JWT_COOKIE_SECURE": _bool("COOKIE_SECURE", env == "production"),
        "JWT_COOKIE_SAMESITE": "Strict",
        "JWT_COOKIE_CSRF_PROTECT": True,
        "JWT_REFRESH_COOKIE_PATH": "/api/v1/auth",
        "RATELIMIT_STORAGE_URI": os.getenv("REDIS_URL", "memory://"),
        "RATELIMIT_ENABLED": _bool("RATELIMIT_ENABLED", True),
        "MAX_CONTENT_LENGTH": 11 * 1024 * 1024,  # file limit plus multipart overhead
        "MAX_DOCUMENT_BYTES": 10 * 1024 * 1024,
        "MAX_DOCUMENTS_PER_CITIZEN": 50,
        "REDIS_URL": os.getenv("REDIS_URL", "memory://"),
        "TASKS_MODE": os.getenv("TASKS_MODE", "celery"),
        "OCR_LANGUAGES": os.getenv("OCR_LANGUAGES", "eng+hin"),
        "LLM_PROVIDER": os.getenv("LLM_PROVIDER", "none"),
        "LLM_MODEL": os.getenv("LLM_MODEL", ""),
        "OLLAMA_URL": os.getenv("OLLAMA_URL", "http://localhost:11434"),
        "OPENAI_API_KEY": os.getenv("OPENAI_API_KEY", ""),
        "EMBEDDINGS": os.getenv("EMBEDDINGS", "lexical"),
        "EMBEDDING_MODEL": os.getenv(
            "EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        "CHROMA_URL": os.getenv("CHROMA_URL", ""),
        "CHROMA_PATH": os.getenv("CHROMA_PATH", "var/chroma"),
        "CHROMA_COLLECTION": os.getenv("CHROMA_COLLECTION", "jansetu"),
        "STORAGE_BACKEND": os.getenv("STORAGE_BACKEND", "filesystem"),
        "STORAGE_PATH": os.getenv("STORAGE_PATH", "var/documents"),
        "S3_BUCKET": os.getenv("S3_BUCKET", "jansetu-documents"),
        "S3_ENDPOINT_URL": os.getenv("S3_ENDPOINT_URL", ""),
        "SCANNER": os.getenv("SCANNER", "none"),
        "CLAMD_HOST": os.getenv("CLAMD_HOST", "clamav"),
        "CLAMD_PORT": int(os.getenv("CLAMD_PORT", "3310")),
        "ALLOW_UNSCANNED_UPLOADS": _bool("ALLOW_UNSCANNED_UPLOADS"),
        # 0 means keep. Set these only from an approved retention policy.
        "RETENTION_CLOSED_DAYS": int(os.getenv("RETENTION_CLOSED_DAYS") or 0),
        "RETENTION_NOTIFICATION_DAYS": int(os.getenv("RETENTION_NOTIFICATION_DAYS") or 0),
        # Per client address. An office behind one address may need more.
        "LOGIN_RATE_LIMIT": os.getenv("LOGIN_RATE_LIMIT") or "10 per minute",
        "TRUSTED_PROXIES": int(os.getenv("TRUSTED_PROXIES", "1")),
        "RATELIMIT_DEFAULT": os.getenv("RATELIMIT_DEFAULT", "600 per minute"),
    }
